# Agente de clientes – TML Studio

Agente de IA que busca negocios con local en una zona, revisa su web, detecta oportunidades de mejora y deja un mensaje personalizado listo para mandar por WhatsApp o Instagram. Nada se envía solo: cada mensaje se revisa y se manda a mano.

## Sobre el proyecto

Es el cuarto proyecto del curso de Python e IA que estoy haciendo, y el primero que es un **agente**: en vez de responder una pregunta, la IA decide qué buscar, qué webs analizar y qué negocios guardar, usando herramientas que le doy.

Lo armé para prospectar clientes para TML Studio: emprendedores con local que todavía no venden online o tienen una web que no les trae clientes. El rubro y la zona se escriben libremente en cada búsqueda.

Tiene cuentas de usuario: cada persona que se registra ve y gestiona solo sus propios negocios. Para crear una cuenta hace falta un código de invitación, así nadie de afuera puede usar los créditos de la API.

Recuperación de contraseña con autogestión: al crear la cuenta se muestra un código de recuperación una sola vez. Con ese código, desde "¿Olvidaste tu contraseña?", cada usuario puede poner una contraseña nueva sin depender de nadie. Cada código sirve una vez y se puede generar uno nuevo desde la sesión. Como respaldo, `reset_password.py` permite cambiar una contraseña desde la terminal.

## Cómo funciona

1. Elegís el rubro, la zona y cuántos negocios querés.
2. El agente (Claude) usa tres herramientas:
   - **web_search**: busca negocios reales en Google, Maps, directorios e Instagram.
   - **analyze_website**: entra a la web de cada uno y mide la velocidad, si usa https, si está pensada para celular, si tiene links a redes y si muestra precios.
   - **save_prospect**: guarda en la base los que encajan con el brief, con su diagnóstico y el mensaje.
3. La página muestra cada negocio con sus datos de contacto (teléfono, email, Instagram, web y dirección), sus señales, el diagnóstico y el mensaje editable.
4. "Abrir WhatsApp" abre el chat con el mensaje ya escrito. Después lo marcás como contactado o descartado.

El criterio del agente (a quién buscar, qué señales mirar, qué ofrecer y cómo escribir) está en `data/brief.md`.

## Estructura

- `agent.py`: el agente, con el ciclo de ida y vuelta con Claude y sus herramientas
- `tools.py`: las herramientas (analizar una web, leer el brief, armar el link de WhatsApp)
- `database.py`: la base de datos (Postgres en Supabase) con las cuentas, las sesiones y los negocios de cada cuenta
- `migrate_to_supabase.py`: copia a Supabase los datos de la versión anterior, que usaba SQLite
- `api.py`: la API (FastAPI) que conecta todo con la página
- `index.html`, `style.css`, `script.js`: la interfaz

## Tecnologías

- **Backend:** Python, FastAPI, PostgreSQL (Supabase), Claude API (tool use + web search), httpx, BeautifulSoup
- **Cuentas:** contraseñas y códigos de recuperación guardados con hash (PBKDF2) y sesiones con token
- **Frontend:** HTML, CSS, JavaScript

## Correrlo en local

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
echo "ANTHROPIC_API_KEY=tu_api_key" > .env
echo "REGISTRATION_CODE=un_codigo_que_elijas" >> .env
echo "DATABASE_URL=la_conexion_de_supabase" >> .env
uvicorn api:app --reload
```

Después abrí http://127.0.0.1:8000

Creá tu cuenta desde la página con el código de invitación. También se puede correr solo el agente desde la terminal: `python3 agent.py tu_usuario "rubro" "zona"`

## Deploy

- **Base de datos:** Supabase (Postgres), con la conexión *Session pooler*. Las tablas se crean solas al arrancar.
- **Servidor:** Render. Build: `pip install -r requirements.txt` · Start: `uvicorn api:app --host 0.0.0.0 --port $PORT`
- **Variables de entorno:** `ANTHROPIC_API_KEY`, `REGISTRATION_CODE` y `DATABASE_URL`

## Autor

**Tomás Millán**: publicista y desarrollador frontend, fundador de [TML Studio](https://tmlstudio.online).

[LinkedIn](https://www.linkedin.com/in/tomasmillanlanhozo/) · [GitHub](https://github.com/tomasmillan)
