import json

import anthropic

from database import init_db, list_known_names, save_prospect
from tools import MODEL, analyze_site, client, read_brief

MAX_TURNS = 30
MAX_SEARCHES = 12

CLIENT_TOOLS = [
    {
        "name": "analyze_website",
        "description": (
            "Entra a la web de un negocio y devuelve datos medidos: tiempo de carga, si usa https, "
            "si está pensada para celular, links a Instagram y WhatsApp, si muestra precios o carrito, "
            "y un extracto del texto. Usala con cada negocio que tenga web antes de guardarlo."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "La URL de la web del negocio"},
            },
            "required": ["url"],
        },
    },
    {
        "name": "save_prospect",
        "description": (
            "Guarda un negocio que encaja con el brief, con sus datos de contacto, su diagnóstico "
            "y el mensaje para mandarle por WhatsApp o Instagram. Devuelve si se guardó o si ya existía."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Nombre del negocio"},
                "category": {"type": "string", "description": "Rubro del negocio"},
                "address": {"type": "string", "description": "Dirección, si la encontraste"},
                "phone": {"type": "string", "description": "Teléfono o WhatsApp, solo si lo encontraste publicado"},
                "email": {"type": "string", "description": "Email de contacto, solo si lo encontraste publicado"},
                "website": {"type": "string", "description": "URL de la web, si tiene"},
                "instagram": {"type": "string", "description": "URL del Instagram, si lo encontraste"},
                "signals": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Señales del brief que encontraste, en frases cortas",
                },
                "diagnosis": {"type": "string", "description": "Diagnóstico de 2 o 3 oraciones y qué servicio ofrecerle"},
                "message": {"type": "string", "description": "El mensaje para mandarle, listo para enviar"},
            },
            "required": ["name", "category", "signals", "diagnosis", "message"],
        },
    },
]


def build_system_prompt(brief, category, zone, max_prospects, known_names):
    known = ", ".join(known_names) if known_names else "ninguno todavía"
    return f"""Sos el agente de prospección de TML Studio, la agencia de Tomás Millán.
Tu trabajo es encontrar negocios que puedan ser clientes, analizarlos y dejarle a Tomás un mensaje listo para mandarles.

BRIEF DE LA AGENCIA:
{brief}

TAREA DE HOY:
- Rubro: {category}
- Zona: {zone}
- Guardá hasta {max_prospects} negocios nuevos que encajen con el brief.
- No guardes estos, porque ya están en la base: {known}

CÓMO TRABAJAR:
1. Usá web_search para encontrar negocios reales de ese rubro en esa zona: fichas de Google Maps, directorios, Instagram, sus webs.
2. Para cada candidato, conseguí sus datos de contacto: teléfono o WhatsApp, email, Instagram, web y dirección.
   Buscalos en su ficha de Google Maps, en su web (pie de página, sección contacto) y en su Instagram.
3. Si tiene web, usá analyze_website antes de decidir.
4. Guardá con save_prospect solo los que muestran señales del brief y tienen al menos un dato de contacto
   (teléfono, email o Instagram). Si un negocio ya está muy bien resuelto, salteálo.
5. Cuando llegues a {max_prospects} guardados, o no encuentres más candidatos, terminá con un resumen corto.

REGLAS:
- Nunca inventes datos. Si no encontraste el teléfono, el email, la web o el Instagram, dejalos vacíos.
- Si el rubro pedido no coincide con el brief, aplicá igual el mismo criterio: negocios independientes con margen para mejorar su presencia online.
- No uses cadenas grandes ni franquicias: buscamos emprendedores y locales independientes.

EL MENSAJE:
- En español rioplatense, cálido y directo, como lo escribiría Tomás. Tuteando.
- Máximo 4 o 5 líneas.
- Empezá con un detalle concreto y real de ese negocio, para que se note que lo miraste.
- Nombrá una sola oportunidad de mejora, sin criticar.
- Podés mencionar el caso de Trenti en una frase.
- Sin precios. Cerrá con una pregunta simple para que respondan.
- Firmá: Tomás, TML Studio."""


def run_tool(tool_name, tool_input, context):
    if tool_name == "analyze_website":
        return analyze_site(tool_input["url"], include_diagnosis=False)

    if tool_name == "save_prospect":
        prospect = {**tool_input, "zone": context["zone"]}
        prospect_id = save_prospect(context["user_id"], prospect)
        if prospect_id is None:
            return {"saved": False, "reason": "Ya existía en la base"}
        context["saved_ids"].append(prospect_id)
        return {"saved": True, "id": prospect_id, "saved_count": len(context["saved_ids"])}

    return {"error": f"Herramienta desconocida: {tool_name}"}


def run_agent(user_id, category, zone, max_prospects=5, on_event=print):
    init_db()
    brief = read_brief()
    context = {"user_id": user_id, "zone": zone, "saved_ids": []}

    tools = [
        {
            "type": "web_search_20250305",
            "name": "web_search",
            "max_uses": MAX_SEARCHES,
            "user_location": {
                "type": "approximate",
                "city": "Pilar",
                "region": "Buenos Aires",
                "country": "AR",
                "timezone": "America/Argentina/Buenos_Aires",
            },
        },
        *CLIENT_TOOLS,
    ]
    system_prompt = build_system_prompt(brief, category, zone, max_prospects, list_known_names(user_id, zone))
    messages = [{"role": "user", "content": f"Buscá clientes: {category} en {zone}."}]
    summary = ""

    for _ in range(MAX_TURNS):
        try:
            response = client.messages.create(
                model=MODEL,
                max_tokens=4000,
                system=system_prompt,
                tools=tools,
                messages=messages,
            )
        except anthropic.APIError as e:
            on_event(f"Error de la API de Claude: {e}")
            break

        messages.append({"role": "assistant", "content": response.content})

        for block in response.content:
            if block.type == "server_tool_use" and block.name == "web_search":
                on_event(f"🔎 Buscando: {block.input.get('query', '')}")

        if response.stop_reason == "pause_turn":
            continue

        if response.stop_reason != "tool_use":
            summary = "".join(block.text for block in response.content if block.type == "text").strip()
            break

        tool_results = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            if block.name == "analyze_website":
                on_event(f"🌐 Analizando: {block.input.get('url', '')}")
            if block.name == "save_prospect":
                on_event(f"💾 Guardando: {block.input.get('name', '')}")
            result = run_tool(block.name, block.input, context)
            tool_results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": json.dumps(result, ensure_ascii=False),
                }
            )
        messages.append({"role": "user", "content": tool_results})

    return {"saved_ids": context["saved_ids"], "summary": summary}


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print('Uso: python3 agent.py <usuario> ["rubro"] ["zona"]')
        sys.exit(1)

    from database import get_user_id

    init_db()
    user_id = get_user_id(sys.argv[1])
    if user_id is None:
        print("Ese usuario no existe. Registrate primero desde la página.")
        sys.exit(1)

    category = sys.argv[2] if len(sys.argv) > 2 else "locales de asadores, parrillas y kamados"
    zone = sys.argv[3] if len(sys.argv) > 3 else "Pilar"
    result = run_agent(user_id, category, zone, max_prospects=3)
    print(f"\n✅ Guardados: {len(result['saved_ids'])}")
    print(result["summary"])
