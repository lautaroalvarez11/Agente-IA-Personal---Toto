import os
from dotenv import load_dotenv
from openai import OpenAI
from agent import Agent

# Cargamos las variables de entorno desde el archivo .env
load_dotenv()

# ==========================================
# 1. Configuración del Cliente LLM
# ==========================================
# Conexión local a Ollama con compatibilidad OpenAI estándar
client = OpenAI(
    base_url='http://localhost:11434/v1',
    api_key=os.getenv("OPENAI_API_KEY", "ollama"),
)

selected_model = "qwen3:1.7b"

# Instanciamos a Toto con sandbox y defensas activadas
agent = Agent()

# Límite máximo de pasos automáticos de herramientas por turno para prevenir DoS y loops infinitos (OWASP LLM04)
MAX_TOOL_STEPS = 5

print("\n🤖 ¡Hola! Soy Toto - v1, tu asistente de IA personal y seguro.")
print("🛡️  Sandbox activo: Todas las operaciones se restringen a './workspace/'")
print("📝 Registro de auditoría activo: 'audit.log'")
print("Escribe 'salir', 'exit' o 'bye' para finalizar la sesión.\n")

# ==========================================
# 2. Bucle Principal (Interacción con el usuario)
# ==========================================
while True:
    user_input = input("👤 Vos: ").strip()

    if not user_input:
        continue

    if user_input.lower() in ("salir", "exit", "bye"):
        print("🤖 Toto: ¡Hasta luego!")
        agent.log_audit("SESSION_END", {"status": "User exited"}, "INFO")
        break

    # Registramos la entrada del usuario en el historial
    agent.messages.append({"role": "user", "content": user_input})
    
    # Aplicamos gestión de memoria (ventana deslizante) para evitar desborde de tokens (OWASP LLM04)
    agent.prune_messages()

    # ==========================================
    # 3. Bucle Secundario (Cerebro con límite Anti-DoS)
    # ==========================================
    step_count = 0
    while True:
        step_count += 1
        if step_count > MAX_TOOL_STEPS:
            print("\n⚠️ [SEGURIDAD] Se alcanzó el límite máximo de ejecuciones de herramientas por turno (Anti-DoS).\n")
            agent.log_audit("TOOL_STEP_LIMIT_REACHED", {"max_steps": MAX_TOOL_STEPS}, "SECURITY_BLOCK")
            break

        try:
            response = client.chat.completions.create(
                model=selected_model,
                messages=agent.messages,
                tools=agent.tools
            )

            assistant_msg = response.choices[0].message
            called_tool = agent.process_response(assistant_msg)

            # Si el agente ya no invoca más herramientas y produjo texto final, salimos al bucle de usuario
            if not called_tool:
                break

        except Exception as e:
            print(f"\n❌ Error de comunicación o ejecución: {e}\n")
            agent.log_audit("OLLAMA_CALL_ERROR", {"error": str(e)}, "ERROR")
            break