import os
import sys
import json
from types import SimpleNamespace
from dotenv import load_dotenv
from openai import OpenAI
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich import box

from agent import Agent, console

# ==========================================
# 0. Configuración del Entorno y Codificación
# ==========================================
load_dotenv()

# Asegura codificación UTF-8 en consola de Windows
if sys.stdout.encoding != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

# ==========================================
# 1. Configuración del Cliente LLM
# ==========================================
client = OpenAI(
    base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1"),
    api_key=os.getenv("OPENAI_API_KEY", "ollama"),
)

selected_model = os.getenv("OLLAMA_MODEL", "qwen3:1.7b")

# Límite máximo de pasos automáticos de herramientas por turno para prevenir DoS (OWASP LLM04)
MAX_TOOL_STEPS = 5

# Instanciamos el agente con el sandbox y las defensas activadas
agent = Agent(console_instance=console)

# =================================================
# 2. Funciones Visuales y Comandos de Barra (/slash)
# =================================================
def show_banner():
    """Muestra el banner de bienvenida estilo Claude CLI / Antigravity CLI."""
    banner_content = (
        "[bold cyan]🤖 Toto - v1 [/bold cyan][bold white]│ Asistente Personal Local [/bold white]\n\n"
        f"  • Modelo:      [bold magenta]{selected_model}[/bold magenta] (Ollama Local)\n"
        "  • Sandbox:     [bold green]./workspace/[/bold green] (Aislamiento físico estricto)\n"
        "  • Auditoría:   [bold yellow]audit.log[/bold yellow] (Trazabilidad forense activa)\n"
        "  • Atajos:      Escribe [bold cyan]/help[/bold cyan] para ver comandos o [bold cyan]/exit[/bold cyan] para salir"
    )

    panel = Panel(
        banner_content,
        title="[bold cyan]Toto CLI[/bold cyan]",
        subtitle="[dim]Desarrollado por Lautaro Álvarez[/dim]",
        border_style="cyan",
        box=box.ROUNDED,
        padding=(1, 2)
    )
    console.print(panel)
    console.print()

def show_help():
    """Muestra el panel de ayuda de comandos y capacidades."""
    table = Table(title="📖 Comandos Disponibles en Toto CLI", box=box.ROUNDED, border_style="cyan")
    table.add_column("Comando", style="bold cyan", no_wrap=True)
    table.add_column("Descripción", style="white")
    
    table.add_row("/help", "Muestra este menú de ayuda y comandos.")
    table.add_row("/clear", "Limpia la terminal y reinicia la memoria activa de la sesión.")
    table.add_row("/tokens", "Muestra el estado gráfico de uso de memoria contextual (OWASP LLM04).")
    table.add_row("/audit", "Muestra los últimos 5 eventos de seguridad registrados en audit.log.")
    table.add_row("/model", f"Muestra el modelo configurado actualmente ({selected_model}).")
    table.add_row("/exit, salir, bye", "Finaliza la sesión del asistente de forma segura.")
    
    console.print(table)
    console.print()

def show_tokens_info(ag: Agent):
    """Muestra una barra gráfica con el consumo de tokens de la memoria contextual."""
    used = ag.get_total_context_tokens()
    limit = ag.MAX_CONTEXT_TOKENS
    pct = min(100, int((used / limit) * 100))

    bar_len = 24
    filled = int(bar_len * (pct / 100))
    bar_str = "█" * filled + "░" * (bar_len - filled)

    color = "green" if pct < 60 else "yellow" if pct < 85 else "red"

    panel = Panel(
        f"[bold white]Consumo de Memoria Contextual (Ventana Deslizante):[/bold white]\n\n"
        f"  • Tokens estimados: [{color}]{used}[/] / {limit} [{color}][{bar_str}][/] {pct}%\n"
        f"  • Mensajes activos: [cyan]{len(ag.messages)}[/cyan]\n"
        f"  • Modelo actual:    [magenta]{selected_model}[/magenta]",
        title="[bold cyan]📊 Estado del Contexto (OWASP LLM04)[/bold cyan]",
        border_style="cyan",
        box=box.ROUNDED,
        padding=(1, 2)
    )
    console.print(panel)
    console.print()

def show_audit_history(ag: Agent):
    """Muestra una tabla con los últimos eventos de seguridad de audit.log."""
    if not ag.audit_log_path.exists():
        console.print("[dim yellow]Aún no se registran eventos en audit.log.[/dim yellow]\n")
        return

    try:
        with open(ag.audit_log_path, "r", encoding="utf-8") as f:
            lines = [l.strip() for l in f if l.strip()]

        last_events = lines[-5:]
        table = Table(title="🛡️ Registro Forense Reciente (audit.log)", box=box.ROUNDED, border_style="yellow")
        table.add_column("Hora", style="dim", no_wrap=True)
        table.add_column("Evento", style="bold cyan")
        table.add_column("Estado", style="bold")
        table.add_column("Detalles", style="white")

        for raw in last_events:
            entry = json.loads(raw)
            dt = entry.get("timestamp", "").split("T")[-1][:8]
            event = entry.get("event", "")
            status = entry.get("status", "")
            det_str = json.dumps(entry.get("details", {}), ensure_ascii=False)

            status_style = "green" if status in ("SUCCESS", "APPROVED") else "red" if "BLOCK" in status or status == "DENIED" else "yellow"
            table.add_row(dt, event, f"[{status_style}]{status}[/{status_style}]", det_str[:55] + ("..." if len(det_str) > 55 else ""))

        console.print(table)
        console.print()
    except Exception as e:
        console.print(f"[bold red]Error al consultar audit.log:[/bold red] {e}\n")

def handle_slash_command(cmd: str, ag: Agent) -> bool:
    """Procesa comandos de barra (/slash). Retorna True si el comando fue procesado."""
    cmd_lower = cmd.strip().lower()

    if cmd_lower == "/help":
        show_help()
        return True
    elif cmd_lower == "/clear":
        console.clear()
        ag.messages = [ag.messages[0]]  # Conserva el System Prompt
        show_banner()
        console.print("[green]✓ Consola y memoria de sesión reiniciadas con éxito.[/green]\n")
        return True
    elif cmd_lower == "/tokens":
        show_tokens_info(ag)
        return True
    elif cmd_lower == "/audit":
        show_audit_history(ag)
        return True
    elif cmd_lower == "/model":
        console.print(f"[dim]Modelo configurado:[/dim] [bold magenta]{selected_model}[/bold magenta]\n")
        return True
    elif cmd_lower in ("/exit", "salir", "exit", "bye"):
        console.print("[bold cyan]🤖 Toto: ¡Hasta luego! Sesión cerrada con seguridad.[/bold cyan]\n")
        ag.log_audit("SESSION_END", {"status": "User exited cleanly"}, "INFO")
        sys.exit(0)

    return False

# ==========================================
# 3. Bucle Principal (Interacción con el usuario)
# ==========================================
def run_cli():
    show_banner()

    while True:
        try:
            user_input = console.input("[bold cyan]vos ❯ [/bold cyan]").strip()
        except (KeyboardInterrupt, EOFError):
            console.print("\n[dim]Sesión interrumpida por el usuario.[/dim]")
            break

        if not user_input:
            continue

        # Manejo de comandos de barra (/help, /clear, /tokens, /audit, /exit)
        if user_input.startswith("/") or user_input.lower() in ("salir", "exit", "bye"):
            if handle_slash_command(user_input, agent):
                continue

        # Registramos la entrada del usuario en el historial
        agent.messages.append({"role": "user", "content": user_input})

        # Gestión de memoria contextual (ventana deslizante atómica por tokens)
        agent.prune_messages()

        # ==========================================
        # 4. Bucle de Razonamiento ReAct con Streaming
        # ==========================================
        step_count = 0
        while True:
            step_count += 1
            if step_count > MAX_TOOL_STEPS:
                console.print("\n[bold red]⚠️ [SEGURIDAD] Se alcanzó el límite máximo de pasos por turno (Anti-DoS / OWASP LLM04).[/bold red]\n")
                agent.log_audit("TOOL_STEP_LIMIT_REACHED", {"max_steps": MAX_TOOL_STEPS}, "SECURITY_BLOCK")
                break

            try:
                full_content = ""
                accumulated_tool_calls = {}
                has_printed_header = False

                # Spinner de pensamiento fluido
                with console.status("[bold cyan]⠋ Toto está pensando...[/bold cyan]", spinner="dots") as status:
                    stream = client.chat.completions.create(
                        model=selected_model,
                        messages=agent.messages,
                        tools=agent.tools,
                        stream=True
                    )

                    for chunk in stream:
                        if not chunk.choices:
                            continue

                        delta = chunk.choices[0].delta

                        # 1. Streaming de texto conversacional en tiempo real
                        if delta.content:
                            if not has_printed_header:
                                status.stop()
                                console.print("[bold cyan]🤖 Toto: [/bold cyan]", end="")
                                has_printed_header = True

                            console.print(delta.content, end="")
                            full_content += delta.content

                        # 2. Acumulación estructurada de llamadas a herramientas (Tool Calling)
                        if delta.tool_calls:
                            for tc in delta.tool_calls:
                                idx = tc.index
                                if idx not in accumulated_tool_calls:
                                    accumulated_tool_calls[idx] = {
                                        "id": tc.id or f"call_{idx}",
                                        "name": "",
                                        "arguments": ""
                                    }
                                if tc.function:
                                    if tc.function.name:
                                        accumulated_tool_calls[idx]["name"] += tc.function.name
                                        status.update(f"[bold yellow]⚙️ Preparando herramienta: {accumulated_tool_calls[idx]['name']}...[/bold yellow]")
                                    if tc.function.arguments:
                                        accumulated_tool_calls[idx]["arguments"] += tc.function.arguments

                if has_printed_header:
                    console.print("\n")

                # Construimos el objeto asistente para procesar herramientas si existieron
                tool_calls_list = []
                for idx in sorted(accumulated_tool_calls.keys()):
                    tc_data = accumulated_tool_calls[idx]
                    tool_calls_list.append(
                        SimpleNamespace(
                            id=tc_data["id"],
                            type="function",
                            function=SimpleNamespace(
                                name=tc_data["name"],
                                arguments=tc_data["arguments"]
                            )
                        )
                    )

                assistant_msg = SimpleNamespace(
                    role="assistant",
                    content=full_content if full_content else None,
                    tool_calls=tool_calls_list if tool_calls_list else None
                )

                called_tool = agent.process_response(assistant_msg, streamed=has_printed_header)

                # Si el agente ya no invoca más herramientas y produjo texto final, volvemos al usuario
                if not called_tool:
                    break

            except Exception as e:
                err_msg = str(e)
                if "Connection error" in err_msg or "11434" in err_msg:
                    console.print(Panel(
                        f"[bold red]No se pudo conectar con Ollama en local.[/bold red]\n\n"
                        f"• Asegúrate de que Ollama esté corriendo: [bold green]ollama run {selected_model}[/bold green]\n"
                        f"• Verifica el puerto por defecto: [cyan]http://localhost:11434[/cyan]",
                        title="[bold red]❌ Error de Conexión Local[/bold red]",
                        border_style="red",
                        box=box.ROUNDED
                    ))
                else:
                    console.print(f"\n[bold red]❌ Error de comunicación o ejecución:[/bold red] {err_msg}\n")

                agent.log_audit("OLLAMA_CALL_ERROR", {"error": err_msg}, "ERROR")
                break

if __name__ == "__main__":
    run_cli()