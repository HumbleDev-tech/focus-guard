// English keys are canonical across the UI, stored preferences, and service messages.
const spanish: Record<string, string> = {
  Home: "Inicio",
  Blocks: "Bloqueos",
  Schedule: "Horarios",
  Settings: "Ajustes",
  Language: "Idioma",
  "Main navigation": "Navegación principal",
  Focus: "Concentración",
  Duration: "Duración",
  "Blocking mode": "Modo de bloqueo",
  Strict: "Estricto",
  "Strict session": "Sesión estricta",
  "Start session": "Iniciar sesión",
  "End session": "Finalizar sesión",
  SCHEDULED: "PROGRAMADA",
  "IN PROGRESS": "EN CURSO",
  "FOCUS TIME": "TIEMPO DE ENFOQUE",
  "Preview · Timer only": "Vista previa · Solo temporizador",
  "Status unavailable": "Estado sin verificar",
  "No sites selected · Timer only": "Sin sitios · Solo temporizador",
  "Selected sites": "Sitios seleccionados",
  "Blocked sites": "Bloqueo activo",
  "Always blocked": "Bloqueo indefinido",
  "When to block": "Cuándo bloquear",
  "In session": "Por sesión",
  Always: "Siempre",
  "Sites stay blocked until you remove them, even after a restart.":
    "Se bloquean hasta que los quites, incluso al reiniciar.",
  "Sites are blocked only during a session.":
    "Solo se bloquean mientras dura la sesión.",
  Retry: "Reintentar",
  "Add site": "Añadir sitio",
  "You can edit this list when the strict session ends.":
    "Podrás editar la lista al terminar la sesión estricta.",
  "Also blocked during sessions": "También en sesiones",
  "Also on the Always list": "También en Siempre",
  "Pause 30 min": "Pausar 30 min",
  Resume: "Reanudar",
  Paused: "En pausa",
  Remove: "Quitar",
  "No sites on this list yet.": "Aún no hay sitios en esta lista.",
  "Preview only · No network blocking": "Vista previa sin bloqueo de red",
  "Always block": "Bloquear siempre",
  "Add to session": "Añadir a la sesión",
  Close: "Cerrar",
  "Search or enter domain": "Buscar o escribir dominio",
  "Search or enter a domain": "Buscar o escribir un dominio",
  "Add domain": "Añadir dominio",
  "Strict session in progress": "Sesión estricta en curso",
  "Enter a full domain, such as example.com.":
    "Escribe el dominio completo, por ejemplo, ejemplo.com.",
  "Repeat a session weekly using your device’s local time.":
    "Repite una sesión cada semana según la hora local del equipo.",
  "Preview only. Automatic scheduling requires the Linux service.":
    "Vista previa. La programación automática requiere el servicio de Linux.",
  "Enable schedule": "Activar horario",
  From: "Desde",
  Until: "Hasta",
  "Choose a day.": "Selecciona un día.",
  "Choose different start and end times.": "Elige horas diferentes.",
  "Ends the next day.": "Termina al día siguiente.",
  "Strict mode": "Modo estricto",
  "Save schedule": "Guardar horario",
  "Saved sites": "Sitios guardados",
  "Session start and end notifications": "Avisos de inicio y fin",
  "Closing the window keeps Cabo in the system tray. Quitting from the tray keeps blocking active without notifications.":
    "Al cerrar la ventana, Cabo sigue en la bandeja. Si sales desde la bandeja, los bloqueos continúan sin avisos.",
  Appearance: "Apariencia",
  "Pure black for OLED and AMOLED displays.":
    "Negro puro para pantallas OLED y AMOLED.",
  "Accent color": "Color de acento",
  System: "Sistema",
  Light: "Claro",
  Dark: "Oscuro",
  Navy: "Marino",
  Ivory: "Marfil",
  Terracotta: "Teja",
  "Sea green": "Verde mar",
  Violet: "Violeta",
  Mint: "Menta",
  Blue: "Azul",
  Pink: "Rosa",
  Amber: "Ámbar",
  Gray: "Gris",
  Monday: "Lunes",
  Tuesday: "Martes",
  Wednesday: "Miércoles",
  Thursday: "Jueves",
  Friday: "Viernes",
  Saturday: "Sábado",
  Sunday: "Domingo",
  "Social media": "Redes sociales",
  "Video and streaming": "Vídeo y streaming",
  "Communities and memes": "Comunidades y memes",
  Messaging: "Mensajería",
  Shopping: "Compras",
  Games: "Juegos",
  "Blocking may start now if the scheduled time has already begun. A strict session cannot be canceled. Continue?":
    "Si estás dentro del horario, el bloqueo puede comenzar ahora. Una sesión estricta no se puede cancelar. ¿Continuar?",
  "Schedule saved.": "Horario guardado.",
  "Preview saved. Blocking remains off.":
    "Vista previa guardada sin activar bloqueos.",
  "Could not access the schedule. Check the service.":
    "No se pudo acceder al horario. Comprueba el servicio.",
  "Could not save or restore the session.":
    "No se pudo guardar o recuperar la sesión.",
  "Could not verify the Always list.":
    "No se pudo verificar el bloqueo indefinido.",
  "You can add up to 256 sites.": "Máximo 256 sitios.",
  "Already on your list.": "Ya está en tu lista.",
  "Enter a valid domain, such as example.com.":
    "Escribe un dominio válido, como ejemplo.com.",
  "Linux service unavailable. Check your Cabo installation.":
    "Servicio Linux no disponible. Revisa la instalación de Cabo.",
  "Action unavailable during this session":
    "Acción no disponible durante esta sesión",
  "Session busy": "Sesión ocupada",
  "Action unavailable during the current session.":
    "Operación no permitida en la sesión actual.",
  "Invalid domain": "Dominio inválido",
  "Maximum 256 sites": "Máximo 256 sitios",
  "The hosts file must be a regular file.": "hosts debe ser un archivo regular",
  "The hosts file changed during the operation.":
    "hosts cambió durante la operación",
  "Invalid start marker": "Inicio inválido",
  "Invalid end marker": "Fin inválido",
  "Invalid marker order": "Orden inválido",
  "Ambiguous markers": "Marcadores ambiguos",
  "Request too large": "Solicitud demasiado grande",
  "Socket closed": "Socket cerrado",
  "Choose days and different start and end times.":
    "Elige días y horas diferentes.",
};

export function translate(language: string, text: string): string {
  return language === "es" && Object.hasOwn(spanish, text)
    ? spanish[text]
    : text;
}
