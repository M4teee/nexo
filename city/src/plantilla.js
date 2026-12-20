/* Marcado de la interfaz de Nexo. Se inserta dentro de un elemento .nexo (página o vista de Obsidian). */
export const PLANTILLA = `<div class="app" id="app">
  <nav class="rail brk" aria-label="Secciones">
    <button class="menu" hidden aria-label="Menú de aplicaciones"><svg viewBox="0 0 20 20" width="18" height="18" fill="#e9e9e9"><circle cx="4" cy="4" r="1.6"/><circle cx="10" cy="4" r="1.6"/><circle cx="16" cy="4" r="1.6"/><circle cx="4" cy="10" r="1.6"/><circle cx="10" cy="10" r="1.6"/><circle cx="16" cy="10" r="1.6"/><circle cx="4" cy="16" r="1.6"/><circle cx="10" cy="16" r="1.6"/><circle cx="16" cy="16" r="1.6"/></svg></button>
    <hr>
    <button class="ic brk" aria-current="page" data-sec="mapa" aria-label="Mapa"><svg viewBox="0 0 20 20"><rect x="5.5" y="5.5" width="9" height="9"/><rect x="8.5" y="8.5" width="3" height="3"/><path d="M8 2.5v3M12 2.5v3M8 14.5v3M12 14.5v3M2.5 8h3M2.5 12h3M14.5 8h3M14.5 12h3"/></svg><span class="tip">Mapa</span></button>
    <hr class="s">
    <button class="ic" hidden aria-label="Seguridad"><svg viewBox="0 0 20 20"><path d="M10 2.5l6 2.3v4.6c0 3.9-2.6 6.6-6 8-3.4-1.4-6-4.1-6-8V4.8z"/><path d="M10.8 6.5L8.6 10h2.8l-2.2 3.5"/></svg><span class="tip">Seguridad</span></button>
    <hr class="s">
    <button class="ic" data-sec="focos" aria-label="Explorar focos"><svg viewBox="0 0 20 20"><circle cx="10" cy="10" r="6.5"/><path d="M5.4 5.4l9.2 9.2M14.6 5.4l-9.2 9.2"/></svg><span class="tip">Explorar focos</span></button>
    <hr class="s">
    <button class="ic" hidden aria-label="Permisos"><svg viewBox="0 0 20 20"><rect x="4.5" y="9" width="11" height="8"/><path d="M7 9V6.5a3 3 0 0 1 6 0V9M10 12v2"/></svg><span class="tip">Permisos</span></button>
    <hr class="s">
    <button class="ic" hidden aria-label="Trabajo grupal"><svg viewBox="0 0 20 20"><circle cx="7.5" cy="7" r="2.6"/><path d="M2.5 16c.6-2.8 2.6-4.3 5-4.3s4.4 1.5 5 4.3"/><circle cx="14" cy="7.5" r="2.1"/><path d="M13.8 11.7c1.9.2 3.2 1.5 3.7 3.8"/></svg><span class="tip">Trabajo grupal</span></button>
    <hr class="s">
    <button class="ic" data-sec="ayuda" aria-label="Ayuda y controles"><svg viewBox="0 0 20 20"><path d="M4 11V9.5a6 6 0 0 1 12 0V11"/><rect x="3" y="11" width="3" height="4.5"/><rect x="14" y="11" width="3" height="4.5"/><path d="M16 15.5c0 1.5-1.5 2-3.5 2"/></svg><span class="tip">Ayuda y controles</span></button>
    <div class="grow"></div>
    <hr>
    <button class="ic" hidden aria-label="Perfil"><svg viewBox="0 0 20 20"><circle cx="10" cy="10" r="7.5"/><circle cx="10" cy="8.2" r="2.5"/><path d="M5.4 15.2c1-1.8 2.6-2.7 4.6-2.7s3.6.9 4.6 2.7"/></svg><span class="tip">Perfil</span></button>
    <hr class="s">
    <button class="ic" data-sec="ajustes" aria-label="Ajustes"><svg viewBox="0 0 20 20"><path d="M5 3v14M10 3v14M15 3v14"/><rect x="3.5" y="11" width="3" height="2.5" fill="#111"/><rect x="8.5" y="6" width="3" height="2.5" fill="#111"/><rect x="13.5" y="12.5" width="3" height="2.5" fill="#111"/></svg><span class="tip">Ajustes</span></button>
  </nav>

  <div class="map" id="map">
    <div class="overlay" id="overlay"><svg id="lines" aria-hidden="true"></svg></div>
    <div class="hint" id="hint" hidden></div>
    <div class="zoom">
      <div class="pair"><button id="zin" aria-label="Acercar">+</button><button id="zout" aria-label="Alejar">−</button></div>
      <button id="areas" aria-pressed="true" aria-label="Mostrar nombres de áreas"><svg viewBox="0 0 14 14"><rect x="1.5" y="4.5" width="8" height="8"/><path d="M4.5 4.5V1.5h8v8h-3"/></svg></button>
      <button id="home" aria-label="Encuadrar todo (tecla 0)" title="Encuadrar todo (0)"><svg viewBox="0 0 14 14"><path d="M1 5V1h4M9 1h4v4M13 9v4H9M5 13H1V9"/></svg></button>
      <button id="hide-all" aria-pressed="false" aria-label="Vista limpia: ocultar todos los paneles (tecla H)" title="Vista limpia (H)"><svg viewBox="0 0 14 14"><path d="M1 7s2.3-4 6-4 6 4 6 4-2.3 4-6 4-6-4-6-4z"/><circle cx="7" cy="7" r="1.8"/></svg></button>
      <button id="lanes" aria-pressed="false" aria-label="Mostrar carriles aéreos" title="Carriles aéreos"><svg viewBox="0 0 14 14"><path d="M1 10c3-5 9-5 12 0" stroke-dasharray="2 2"/><path d="M1 6c3-3 9-3 12 0" stroke-dasharray="2 2"/></svg></button>
      <button id="leg" aria-pressed="false" aria-label="Cómo leer el mapa"><svg viewBox="0 0 14 14"><circle cx="7" cy="7" r="5.5"/><path d="M7 6.2v4M7 3.9v.3"/></svg></button>
    </div>
    <div class="pin brk" id="pin" hidden aria-live="polite"></div>
    <div class="legend brk" id="legend" hidden>
      <h2>Cómo leer el mapa</h2>
      <ul>
        <li><i class="sw isla"></i><b>Isla</b><span>Una carpeta de primer nivel de la bóveda: Conocimiento, Facultad y Proyectos son focos; Referencias, Inbox, Archivo e Inicio y sistema son soporte. El taller es la infraestructura que gestiona Nexo</span></li>
        <li><i class="sw indice"></i><b>Torre índice</b><span>La nota Home de la isla. Antena = AGENTS.md y pantalla = ESTADO.md, cuando son del foco</span></li>
        <li><i class="sw nucleo"></i><b>Torre de núcleo</b><span>Una materia, un área, un proyecto (su ficha) o la base curricular. Una materia inactiva está en penumbra</span></li>
        <li><i class="sw recurso"></i><b>Documento</b><span>Un archivo real. Silueta por tipo: escalonado = apunte de teoría, galpón = práctica, monolito = parcial o documento, silos = fuente PDF, aguja = concepto, archivo bajo = referencia. Altura = extensión</span></li>
        <li><i class="sw techo"></i><b>Corona de luz</b><span>Todo lo que tiene significado y se puede elegir</span></li>
        <li><i class="sw ambiental"></i><b>Relleno ambiental</b><span>Más oscuro y sin corona: da escala, no representa archivos</span></li>
        <li><i class="sw autopista"></i><b>Anillo índice</b><span>Rodea la torre índice: la Home que lista a los núcleos</span></li>
        <li><i class="sw avenida-p"></i><b>Avenida</b><span>Contención: de la isla a cada núcleo, con pórtico que lo nombra</span></li>
        <li><i class="sw troncal"></i><b>Megaviaducto</b><span>Enlaces explícitos entre notas de dos focos. Solo existe si hay enlaces reales</span></li>
        <li><i class="sw tubo"></i><b>Conexión tubular</b><span>Enlaces explícitos con una isla de soporte</span></li>
        <li><i class="sw ruta"></i><b>Líneas al elegir</b><span>Enlaces de la nota elegida (salientes y entrantes) y su camino a su núcleo. Nunca se infieren</span></li>
        <li><i class="sw vehiculo"></i><b>Vehículo</b><span>Una skill de 99-sistema/skills. Visita los lugares donde interviene según su descripción</span></li>
        <li><i class="sw unidad"></i><b>Unidad</b><span>Herramienta de IA o automatización</span></li>
      </ul>
    </div>
  </div>

  <header class="top brk">
    <div class="brand"><svg viewBox="0 0 24 24" aria-hidden="true"><g fill="#eeeeee"><rect x="10" y="1" width="4" height="4" transform="rotate(45 12 3)"/><rect x="5" y="6" width="4" height="4" transform="rotate(45 7 8)"/><rect x="15" y="6" width="4" height="4" transform="rotate(45 17 8)"/><rect x="0" y="11" width="4" height="4" transform="rotate(45 2 13)"/><rect x="10" y="11" width="4" height="4" transform="rotate(45 12 13)"/><rect x="20" y="11" width="4" height="4" transform="rotate(45 22 13)"/><rect x="5" y="16" width="4" height="4" transform="rotate(45 7 18)"/><rect x="15" y="16" width="4" height="4" transform="rotate(45 17 18)"/><rect x="10" y="21" width="3" height="3" transform="rotate(45 11.5 22.5)"/></g></svg>Nexo</div>
    <div class="nav" id="nav"><button data-sec="resumen" title="Panorama de focos, núcleos y prompts">RESUMEN</button><button data-sec="mapa" aria-current="page" title="La ciudad">MAPA</button><button data-sec="ajustes" title="Calidad gráfica, etiquetas, tráfico y movimiento">AJUSTES</button></div>
    <div class="meta"><span class="loc" id="sinc" title="Estado de la sincronización con la bóveda"><svg viewBox="0 0 14 14"><path d="M7 13s4.5-4.2 4.5-7.3a4.5 4.5 0 0 0-9 0C2.5 8.8 7 13 7 13z"/><circle cx="7" cy="5.8" r="1.5"/></svg><span id="sinc-t">VAULT</span></span><button class="actualizar" id="actualizar" title="Actualizar desde la bóveda" aria-label="Actualizar desde la bóveda"><svg viewBox="0 0 14 14"><path d="M12 7a5 5 0 1 1-1.5-3.6M12 2v3h-3"/></svg></button><span><svg viewBox="0 0 14 14"><circle cx="7" cy="7" r="5.5"/><path d="M7 4v3.2l2 1.3"/></svg><span id="reloj">--:--</span></span></div>
  </header>

  <section class="seccion brk" id="seccion" hidden aria-live="polite"></section>

  <div class="scale" id="scale" role="group" aria-label="Modo de cámara"><button data-z="general" aria-pressed="true" title="Encuadra toda la ciudad (0)">General</button><button data-z="libre" aria-pressed="false" title="Sin movimientos automáticos">Libre</button><button data-z="foco" aria-pressed="false" title="Vuela al elemento elegido (C)">Foco</button></div>

  <section class="unit" id="unit" hidden aria-live="polite">
    <div class="card brk">
      <div class="view" id="view"><span class="vlabel" id="vlabel"></span><button class="hide" id="hide" aria-label="Minimizar tarjeta" title="Minimizar"><svg viewBox="0 0 10 10"><path d="M2 5h6"/></svg></button><button class="hide cerrar" id="cerrar" aria-label="Cerrar tarjeta" title="Cerrar (se reabre desde Herramientas o un marcador)"><svg viewBox="0 0 10 10"><path d="M2.5 2.5l5 5M7.5 2.5l-5 5"/></svg></button><button class="details" id="details" title="Ver dónde vive en el taller">Detalles <svg width="9" height="9" viewBox="0 0 10 10" fill="none" stroke="#eee" stroke-width="1.4"><path d="M2 8l6-6M3.5 2H8v4.5"/></svg></button></div>
      <div class="idrow"><span class="chip" id="u-chip"></span><b id="u-id"></b></div>
      <div class="rows">
        <div><span class="k">Skills</span><span class="v" id="u-cuota"></span></div>
        <div><span class="k">Instrucciones</span><span class="v" id="u-ses"></span></div>
        <div><span class="k">Herramienta</span><span class="v" id="u-ctx"></span></div>
      </div>
      <div class="tabs2" id="u-tabs"><button aria-pressed="true">RENDIMIENTO</button><button aria-pressed="false">SALUD</button></div>
    </div>
    <div class="prog brk">
      <div class="bars"><div class="t" id="p-bars"></div><b id="p-val"></b></div>
      <p id="p-txt"></p>
    </div>
  </section>

  <button class="show brk" id="show" hidden aria-label="Mostrar tarjeta del agente"><svg viewBox="0 0 10 10"><path d="M3.5 2l3 3-3 3"/></svg><b id="show-id"></b><span>Mostrar</span></button>

  <p class="sample" id="sample">Nexo V2.0 · la bóveda real como ciudad · arrastrar: girar · derecho o Mayús: desplazar · rueda: acercar · doble clic: enfocar · Enter: abrir en Obsidian · H: vista limpia · ? ayuda</p>

  <section class="dock min" aria-label="Panel inferior: herramientas, focos, prompts y estadísticas">
    <div class="dtabs" role="tablist" id="dtabs"><button role="tab" data-tab="herramientas" aria-selected="true" title="Codex, OpenCode, Claude Code, Antigravity y automatizaciones">Herramientas</button><button role="tab" data-tab="focos" aria-selected="false">Focos</button><button role="tab" data-tab="prompts" aria-selected="false">Prompts</button><button role="tab" data-tab="estadisticas" aria-selected="false">Estadísticas</button><button class="dmin" id="dock-min" aria-expanded="false" aria-label="Mostrar panel inferior"><svg viewBox="0 0 10 10"><path d="M2 3.5l3 3 3-3"/></svg></button></div>
    <div class="dbody">
      <div class="units" id="units"></div>
      <div class="scrollbar"><button id="sl" aria-label="Desplazar a la izquierda"><svg viewBox="0 0 8 8"><path d="M5.5 1L2.5 4l3 3"/></svg></button><div class="track"><div class="thumb" id="thumb"></div></div><button id="sr" aria-label="Desplazar a la derecha"><svg viewBox="0 0 8 8"><path d="M2.5 1l3 3-3 3"/></svg></button></div>
    </div>
  </section>
</div>`;
