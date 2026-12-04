# ≋ Tidepool — beta 0.4.0

App de escritorio personal para Fedora KDE: tareas, carpetas de proyectos, calendario, pomodoro y dashboard, con tema AMOLED rojo.

Python 3 + PyQt6 (ya viene en Fedora: `python3-pyqt6`). Datos en SQLite local: `~/.local/share/tidepool/tidepool.db`.

## Instalar / ejecutar

```bash
./install.sh              # añade Tidepool al menú de KDE + comando `tidepool`
./install.sh --autostart  # además arranca con la sesión (minimizado en la bandeja)
python3 main.py           # ejecutar sin instalar
tidepool --settings      # abrir directamente Configuración
tidepool --restart       # guardar, pausar el contador y cargar los cambios
tidepool --status        # comprobar revisión y sección de la instancia abierta
```

Al abrir Tidepool desde el menú, compara el código con la revisión cargada. Si cambió,
guarda el estado, pausa el temporizador y se reinicia en la misma sección. El menú
contextual del lanzador también ofrece **Configuración** y **Actualizar y reiniciar Tidepool**.
Una instancia anterior a esta función debe cerrarse una vez con **Ctrl+Q** o **Salir**
en la bandeja; la X puede dejarla activa.

Después de modificar la app: ejecuta las comprobaciones, actualiza el lanzador con
`./install.sh`, aplica `tidepool --restart` y verifica `tidepool --status`. Instalar el
lanzador por sí solo no reinicia una instancia ya abierta. Este flujo actualiza Tidepool;
no instala actualizaciones del sistema operativo.

## Funciones

| Módulo | Qué hace |
|---|---|
| **Dashboard** | Tareas completadas/pendientes/vencidas, gráfico de enfoque de 14 días, enfoque por proyecto (30 días), avance de carpetas, tareas para hoy y agenda. |
| **Tareas** | Subtareas anidadas, prioridad, fecha límite y hora, repetición, guardado explícito, notas, listas inteligentes (Bandeja, Hoy y vencidas, 7 días, Todas, Completadas), búsqueda, menú contextual (mover, duplicar, fecha rápida…). |
| **Proyectos** | Carpetas con color, descripción, fecha límite y **subcarpetas**. Progreso = tareas hechas / total (incluye subcarpetas). Archivar / eliminar. |
| **Calendario** | Vistas Mes / Semana / Día, eventos de todo el día, repeticiones (diaria, L-V, semanal, quincenal, mensual, anual, con fecha fin), recordatorios con notificación de KDE, colores, lugar, enlace a proyecto. No muestra tareas: estas conservan sus vencimientos en su propio módulo. |
| **Calendarios especiales** | Feriados nacionales de Perú, cumpleaños familiares anuales y recordatorios de pagos o citas, independientes de las carpetas de proyectos. Visibilidad configurable en Calendario. |
| **Pomodoro** | Minutos personalizados (enfoque y descanso), ajustes rápidos, arranque automático, modo trabajo/descanso diferenciado, campanas, ruido de fondo, notificación, tarea asociada (el tiempo cuenta para su proyecto), historial. Flowmodoro con bolsa de descanso, modo concentración y panel plegable. Mini-temporizador en la barra lateral y en la bandeja. |

### Atajos

- `Ctrl+1…5` cambian de sección · `Ctrl+6` abre Calendarios especiales · `Ctrl+Q` sale (cerrar la ventana la deja en la bandeja)
- En Pomodoro: `Espacio` iniciar/pausar · `R` reiniciar · `S` saltar
- Escritura rápida de tareas: `Enviar informe mañana !alta #trabajo`
  - fechas: `hoy`, `mañana`, `lunes`…`domingo`
  - prioridad: `!baja`, `!alta`, `!urgente` o `!0`…`!3`
  - proyecto: `#nombre` (vale con el principio del nombre)
- Calendario: doble clic en un día u hora crea un evento; clic en un evento lo edita.
- Las vistas Mes y Semana y los selectores de fecha de eventos comienzan en **domingo**; la semana termina en sábado.

## Estructura

```
main.py                 punto de entrada
tidepool/db.py          SQLite + expansión de eventos recurrentes
tidepool/special_calendars.py  feriados nacionales de Perú, con fuente oficial
tidepool/core.py        bus de eventos + motor pomodoro
tidepool/theme.py       paleta, estilos de trabajo/descanso y hoja AMOLED rojo
tidepool/audio.py       campanas y ruido de fondo
tidepool/widgets.py     tarjetas, gráficos y anillos dibujados a mano, notificaciones
tidepool/views/         dashboard, tasks, projects, calendar, pomodoro
assets/                 icono SVG
```

## Modo trabajo y modo descanso 🔥☕

Trabajo se muestra en **rojo** y descanso en **turquesa**: cartel grande encima del reloj, tarjeta, anillo, botón principal, minitemporizador lateral y modo concentración. El cartel va relleno mientras corre y solo con contorno en pausa.

## Campanas y ruido de fondo 🎵

En **Pomodoro → Sonidos** (panel derecho) o en **⚙ Configuración** elige:

- **Campana al pasar a trabajo** y **a descanso**: Campana clásica, Cuenco tibetano, Marimba, Campanillas, Pitido digital, Gong, un archivo propio o sin sonido. Suena al terminar una fase y al cambiarla a mano. La casilla **Campanas al cambiar de fase** las apaga todas.
- **Ruido de fondo** para cada modo: Lluvia, Olas, Viento, Fogata, Ruido marrón, rosa o blanco, Tic-tac, archivo propio o apagado (valor inicial). Suena solo mientras el contador corre. El botón **Fondo de trabajo/descanso** bajo el reloj lo cambia al instante.
- Cada selector tiene **▶** para probar, y hay volumen separado para campanas y fondo.

La reproducción usa QtMultimedia, incluido en PyQt6.

## Sincronización Bluetooth 📲

1. Empareja el Android y la laptop en sus ajustes Bluetooth. Comprueba que el código mostrado coincida.
2. En Tidepool para Fedora abre **Configuración → Sincronización Bluetooth** y elige tu teléfono. Si acabas de emparejarlo, usa **Actualizar lista de equipos**. La app puede quedar en la bandeja.
3. En APK Tidepool abre **Tareas → Elegir equipo**, permite el acceso a dispositivos cercanos y elige la laptop.

Las dos apps intercambian carpetas, tareas y subtareas, estados de completado, eventos del calendario y sesiones registradas. Desde el teléfono puedes crear carpetas, tareas y subtareas, marcar o reabrir tareas y crear, editar o eliminar eventos. Usa el reloj de una tarea para asociarle el tiempo que registres desde el teléfono.

Android envía cambios al guardarlos y consulta Fedora aproximadamente cada dos segundos mientras está conectado. Si se corta el enlace, conserva los cambios en cola y los reenvía al reconectar. Las sesiones simultáneas cuentan como registros independientes. Mantén ambas apps en la versión 0.4.0 para este intercambio. El tiempo en curso se envía al pausar o terminar el bloque. Tidepool debe estar abierto en Fedora (vale en la bandeja; `./install.sh --autostart` lo arranca con la sesión). Los ajustes, fondos, feriados calculados y contadores en marcha son locales.

Si Fedora no puede cargar el perfil, comprueba que Bluetooth esté encendido y que estén disponibles BlueZ y PyGObject (`python3-gobject` en Fedora). Si Android detiene Tidepool, vuelve a abrir la app para reanudar el enlace.

## Copia de seguridad

Cierra Tidepool por completo antes de copiar el archivo `~/.local/share/tidepool/tidepool.db`.

## Calendarios especiales 🗓️

Abre **Calendarios especiales** desde **☆ Especiales** en el menú, `Ctrl+6`.

- **🇵🇪 Feriados de Perú:** muestra los 16 feriados nacionales del año seleccionado. Semana Santa se calcula para cada año. El conjunto se aplica desde 2024 con las normas consultadas el 29/11/2026: [artículo 6 del DL 713, modificado por la Ley 31822](https://leyes.congreso.gob.pe/Documentos/2021_2026/ADLP/Texto_Consolidado/31822-TXM.pdf). Excluye los días no laborables extraordinarios y los feriados regionales. Funciona sin internet; futuros cambios legales requieren actualizar el código.
- **🎂 Cumpleaños:** pulsa **＋ Cumpleaños** y registra nombre, día y mes; el año de nacimiento no es necesario. Se repite cada año como fecha de todo el día. Puedes editarlo o eliminarlo con **Editar** o doble clic. Los del 29 de febrero aparecen el 28 en años no bisiestos y vuelven al 29 en los bisiestos. Los recordatorios son opcionales, se calculan respecto a las 09:00 y requieren Tidepool abierto, incluso en bandeja.
- **🔔 Recordatorios:** para pagos y suscripciones, alquiler, gas, citas médicas, etc. Pulsa **＋ Recordatorio** (en la pestaña o en el panel derecho del Calendario). Elige fecha, hora opcional, repetición (una sola vez, semanal, cada 2 semanas, **mensual** por defecto o anual), final (nunca, tras varias veces o en una fecha), aviso (por defecto 1 día antes; hasta 1 semana antes), color y notas. Una serie mensual del día 31 usa el último día en los meses más cortos.
- **Quitar un recordatorio repetido:** selecciónalo y pulsa **Quitar…**, o haz clic en una fecha del calendario y luego **Quitar…**. Opciones: **esta fecha y todas las siguientes** (deja de renovar y conserva las anteriores), **solo una cantidad de fechas** desde la elegida (la serie continúa después) o **toda la serie**. Para recuperar fechas sueltas, edita y marca **Restaurar las fechas quitadas**; para reanudar una serie cortada, cambia **Termina** a **Nunca**.
- Los avisos de recordatorios sin hora se calculan para las 09:00 y siguen pendientes durante todo ese día si abres Tidepool más tarde. Requieren la app abierta, incluso en bandeja.
- Las casillas permiten mostrar u ocultar cada calendario en la cuadrícula y la agenda del Calendario. Ocultarlos no borra sus registros ni desactiva recordatorios ya configurados.
- Los cumpleaños se guardan como eventos de un calendario independiente, sin proyecto, tareas ni tiempo de enfoque. Los feriados se calculan al consultar, sin crear filas duplicadas en la base.

La primera vez que se abre una base con eventos tras añadir los recordatorios se crea
`<base>.before-reminders-<fecha-hora>.bak` antes de agregar la tabla de fechas quitadas.

Al abrir una base antigua con eventos se crea una copia SQLite
`<base>.before-special-calendars-<fecha-hora>.bak` antes de añadir la clasificación.
Los eventos anteriores conservan sus proyectos y repeticiones y siguen en el calendario personal.

## Ventanas en mosaico 🖥️

La ventana se puede ajustar a 900×440 píxeles lógicos, comprobado al cambiar de vista.
Los contenidos grandes se desplazan dentro de la aplicación, sin imponer su tamaño
al resto del escritorio. Así puede ocupar un cuarto de una pantalla Full HD,
descontando paneles y decoración de KDE.
El dashboard reorganiza sus tarjetas en dos columnas y apila los gráficos en ventanas estrechas.

Comprobación aislada: `python3 checks/verificar_mosaico.py`.

## Fondo translúcido ✨

Fondo negro al **72 % de opacidad** por defecto, ajustable entre 30 % y 100 % en
**⚙ Configuración**. El texto y los iconos conservan su opacidad. El desenfoque
configurable (0–32 px) afecta al contenido de Tidepool detrás del contador en modo
concentración. No desenfoca el escritorio ni cambia reglas globales de KDE.
A pantalla completa el fondo es opaco.

## Temporizador, paneles y tareas 🛠️

- **☰ Menú** o `Ctrl+B`: oculta y recupera la navegación izquierda. Se recuerda al abrir.
- **⚙ Configuración** en la cabecera: apariencia, intervalos, objetivos y comportamiento del temporizador. Los cambios se guardan al modificarlos.
- En Pomodoro, **⚙ Ajustes ⇄** pliega el panel derecho; arrastra el separador para ajustar su ancho. Se recuerdan la visibilidad y el ancho.
- **◷ Concentración** cubre la ventana con el contador. **Volver / Esc** regresa sin detenerlo; **Espacio** inicia o pausa. Activa **Cubrir ventana al iniciar** para abrirlo al pulsar Play, también desde el minitemporizador o una tarea.
- **Guardar tarea** crea la entrada rápida; el editor tiene otro botón para guardar sus cambios. También conserva el guardado automático. **Detalles ⇄** pliega o recupera todo el editor (nombre, proyecto, fechas, notas y subtareas). Arrastra su separador para estrecharlo hasta 220 px o plegarlo por completo. Se recuerdan el ancho y la visibilidad: seleccionar o crear otra tarea no vuelve a abrirlo si lo dejaste plegado. **Listas ⇄** permite ocultar también las listas y proyectos a la izquierda.
- En Calendario, **Compactar panel ›**, dentro del panel derecho y encima del día, pliega todo ese panel y amplía el calendario. **Panel derecho ⇄**, sobre la cuadrícula, permite recuperarlo. Su separador permite ajustar el ancho desde 200 px; se recuerdan el ancho y la visibilidad. Los controles se distribuyen en varias filas para ocupar menos espacio horizontal. Para cargar cambios del código, sal con **Ctrl+Q** y vuelve a abrir Tidepool; cerrar con la X puede dejar la instancia anterior en la bandeja.
- **Fecha límite** es el vencimiento de la tarea. **Repetición** ofrece diaria, L-V, semanal, quincenal, mensual y anual, con fin opcional. Al completar se crea únicamente la siguiente tarea y sus subtareas pendientes; los vencimientos atrasados saltan hasta la siguiente fecha futura. El historial completado se conserva. Desmarcar y completar otra vez no duplica una sucesora existente. Las repeticiones mensuales conservan el día original cuando existe.
- **Calendario** contiene exclusivamente eventos, horarios y recordatorios. Las tareas y sus vencimientos permanecen en Tareas y Proyectos; se pueden asociar al temporizador. Crear eventos no crea tareas ni inicia un pomodoro.

### Flowmodoro y bolsa de descanso ⏱️

Selecciona **Flowmodoro** en el selector del temporizador. Configura:

- Meta de trabajo = **Flow: pomodoros de trabajo × Trabajo por pomodoro**.
- Bolsa de descanso = **Flow: descansos en la bolsa × Descanso corto**.

Ejemplo: 4 × 25 min = 100 min de trabajo; 4 × 5 min = 20 min de descanso.
El trabajo cuenta hacia arriba. Pulsa **Descansar**, inicia la pausa y consume la bolsa
hacia abajo; puedes volver a **Trabajar** cuando quieras. El cambio de fase queda pausado
hasta pulsar Play. **Pausar** detiene el consumo de ambos presupuestos. No hay descansos
largos automáticos ni crédito adicional de descanso por trabajar. Al agotar una fase,
el contador se detiene y ofrece la otra; nunca permite un saldo negativo.

El bloque iniciado mantiene sus presupuestos aunque edites intervalos. **Reiniciar**
pide confirmación y crea un bloque con los nuevos valores; el historial se conserva.
El bloque se guarda al pausar, cambiar de fase y cerrar normalmente, y cada 15 segundos
mientras corre. Reabrir lo recupera **pausado**; no cuenta el tiempo con la app cerrada.
Los tramos de Flowmodoro suman al tiempo de enfoque y del proyecto; el contador de
pomodoros sigue contando solo intervalos clásicos completos. Cambiar de tarea registra
el tramo anterior con su tarea correspondiente.

Antes de migrar una base antigua que ya contiene tareas, se crea una copia SQLite
`<base>.before-recurrence-<fecha-hora>.bak` junto a ella. La migración agrega campos,
sin eliminar tareas, eventos ni sesiones.

### Comprobaciones

```bash
python3 checks/test_tidepool.py       # motor, migración, repetición, calendario y controles
python3 checks/test_desktop.py        # procesos reales: Configuración, reinicio y recarga de código
python3 checks/verificar_mosaico.py  # navegación con tamaños de ventana reducidos
```

Las comprobaciones usan bases temporales y Qt en modo offscreen. No modifican la base
personal ni prueban notificaciones o sonidos reales de KDE.
