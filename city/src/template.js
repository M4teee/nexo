/* UI markup for Nexo City. Mounted inside a .nexo container (standalone page or Obsidian view). */
import { t } from "./i18n.js";

const e = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

export function template() {
  return `<div class="app" id="app">
  <nav class="rail brk" aria-label="${e(t("sections"))}">
    <button class="menu" hidden aria-label="${e(t("appMenu"))}"><svg viewBox="0 0 20 20" width="18" height="18" fill="#e9e9e9"><circle cx="4" cy="4" r="1.6"/><circle cx="10" cy="4" r="1.6"/><circle cx="16" cy="4" r="1.6"/><circle cx="4" cy="10" r="1.6"/><circle cx="10" cy="10" r="1.6"/><circle cx="16" cy="10" r="1.6"/><circle cx="4" cy="16" r="1.6"/><circle cx="10" cy="16" r="1.6"/><circle cx="16" cy="16" r="1.6"/></svg></button>
    <hr>
    <button class="ic brk" aria-current="page" data-sec="mapa" aria-label="${e(t("map"))}"><svg viewBox="0 0 20 20"><rect x="5.5" y="5.5" width="9" height="9"/><rect x="8.5" y="8.5" width="3" height="3"/><path d="M8 2.5v3M12 2.5v3M8 14.5v3M12 14.5v3M2.5 8h3M2.5 12h3M14.5 8h3M14.5 12h3"/></svg><span class="tip">${e(t("map"))}</span></button>
    <hr class="s">
    <button class="ic" hidden aria-label="${e(t("security"))}"><svg viewBox="0 0 20 20"><path d="M10 2.5l6 2.3v4.6c0 3.9-2.6 6.6-6 8-3.4-1.4-6-4.1-6-8V4.8z"/><path d="M10.8 6.5L8.6 10h2.8l-2.2 3.5"/></svg><span class="tip">${e(t("security"))}</span></button>
    <hr class="s">
    <button class="ic" data-sec="focos" aria-label="${e(t("exploreIslands"))}"><svg viewBox="0 0 20 20"><circle cx="10" cy="10" r="6.5"/><path d="M5.4 5.4l9.2 9.2M14.6 5.4l-9.2 9.2"/></svg><span class="tip">${e(t("exploreIslands"))}</span></button>
    <hr class="s">
    <button class="ic" hidden aria-label="${e(t("permissions"))}"><svg viewBox="0 0 20 20"><rect x="4.5" y="9" width="11" height="8"/><path d="M7 9V6.5a3 3 0 0 1 6 0V9M10 12v2"/></svg><span class="tip">${e(t("permissions"))}</span></button>
    <hr class="s">
    <button class="ic" hidden aria-label="${e(t("teamwork"))}"><svg viewBox="0 0 20 20"><circle cx="7.5" cy="7" r="2.6"/><path d="M2.5 16c.6-2.8 2.6-4.3 5-4.3s4.4 1.5 5 4.3"/><circle cx="14" cy="7.5" r="2.1"/><path d="M13.8 11.7c1.9.2 3.2 1.5 3.7 3.8"/></svg><span class="tip">${e(t("teamwork"))}</span></button>
    <hr class="s">
    <button class="ic" data-sec="ayuda" aria-label="${e(t("helpControls"))}"><svg viewBox="0 0 20 20"><path d="M4 11V9.5a6 6 0 0 1 12 0V11"/><rect x="3" y="11" width="3" height="4.5"/><rect x="14" y="11" width="3" height="4.5"/><path d="M16 15.5c0 1.5-1.5 2-3.5 2"/></svg><span class="tip">${e(t("helpControls"))}</span></button>
    <div class="grow"></div>
    <hr>
    <button class="ic" hidden aria-label="${e(t("profile"))}"><svg viewBox="0 0 20 20"><circle cx="10" cy="10" r="7.5"/><circle cx="10" cy="8.2" r="2.5"/><path d="M5.4 15.2c1-1.8 2.6-2.7 4.6-2.7s3.6.9 4.6 2.7"/></svg><span class="tip">${e(t("profile"))}</span></button>
    <hr class="s">
    <button class="ic" data-sec="ajustes" aria-label="${e(t("settings"))}"><svg viewBox="0 0 20 20"><path d="M5 3v14M10 3v14M15 3v14"/><rect x="3.5" y="11" width="3" height="2.5" fill="#111"/><rect x="8.5" y="6" width="3" height="2.5" fill="#111"/><rect x="13.5" y="12.5" width="3" height="2.5" fill="#111"/></svg><span class="tip">${e(t("settings"))}</span></button>
  </nav>

  <div class="map" id="map">
    <div class="overlay" id="overlay"><svg id="lines" aria-hidden="true"></svg></div>
    <div class="hint" id="hint" hidden></div>
    <div class="zoom">
      <div class="pair"><button id="zin" aria-label="${e(t("zoomIn"))}">+</button><button id="zout" aria-label="${e(t("zoomOut"))}">−</button></div>
      <button id="areas" aria-pressed="true" aria-label="${e(t("showLabels"))}"><svg viewBox="0 0 14 14"><rect x="1.5" y="4.5" width="8" height="8"/><path d="M4.5 4.5V1.5h8v8h-3"/></svg></button>
      <button id="home" aria-label="${e(t("fitAllAria"))}" title="${e(t("fitAllTitle"))}"><svg viewBox="0 0 14 14"><path d="M1 5V1h4M9 1h4v4M13 9v4H9M5 13H1V9"/></svg></button>
      <button id="hide-all" aria-pressed="false" aria-label="${e(t("cleanViewAria"))}" title="${e(t("cleanViewTitle"))}"><svg viewBox="0 0 14 14"><path d="M1 7s2.3-4 6-4 6 4 6 4-2.3 4-6 4-6-4-6-4z"/><circle cx="7" cy="7" r="1.8"/></svg></button>
      <button id="lanes" aria-pressed="false" aria-label="${e(t("airLanesAria"))}" title="${e(t("airLanesTitle"))}"><svg viewBox="0 0 14 14"><path d="M1 10c3-5 9-5 12 0" stroke-dasharray="2 2"/><path d="M1 6c3-3 9-3 12 0" stroke-dasharray="2 2"/></svg></button>
      <button id="leg" aria-pressed="false" aria-label="${e(t("legendTitle"))}"><svg viewBox="0 0 14 14"><circle cx="7" cy="7" r="5.5"/><path d="M7 6.2v4M7 3.9v.3"/></svg></button>
    </div>
    <div class="pin brk" id="pin" hidden aria-live="polite"></div>
    <div class="legend brk" id="legend" hidden>
      <h2>${e(t("legendTitle"))}</h2>
      <ul>
        <li><i class="sw isla"></i><b>${e(t("legIsland"))}</b><span>${e(t("legIslandDesc"))}</span></li>
        <li><i class="sw indice"></i><b>${e(t("legIndex"))}</b><span>${e(t("legIndexDesc"))}</span></li>
        <li><i class="sw nucleo"></i><b>${e(t("legTower"))}</b><span>${e(t("legTowerDesc"))}</span></li>
        <li><i class="sw recurso"></i><b>${e(t("legBuilding"))}</b><span>${e(t("legBuildingDesc"))}</span></li>
        <li><i class="sw techo"></i><b>${e(t("legCrown"))}</b><span>${e(t("legCrownDesc"))}</span></li>
        <li><i class="sw ambiental"></i><b>${e(t("legAmbient"))}</b><span>${e(t("legAmbientDesc"))}</span></li>
        <li><i class="sw autopista"></i><b>${e(t("legRing"))}</b><span>${e(t("legRingDesc"))}</span></li>
        <li><i class="sw avenida-p"></i><b>${e(t("legAvenue"))}</b><span>${e(t("legAvenueDesc"))}</span></li>
        <li><i class="sw troncal"></i><b>${e(t("legViaduct"))}</b><span>${e(t("legViaductDesc"))}</span></li>
        <li><i class="sw tubo"></i><b>${e(t("legTube"))}</b><span>${e(t("legTubeDesc"))}</span></li>
        <li><i class="sw ruta"></i><b>${e(t("legLines"))}</b><span>${e(t("legLinesDesc"))}</span></li>
        <li><i class="sw vehiculo"></i><b>${e(t("legVehicle"))}</b><span>${e(t("legVehicleDesc"))}</span></li>
        <li><i class="sw unidad"></i><b>${e(t("legUnit"))}</b><span>${e(t("legUnitDesc"))}</span></li>
      </ul>
    </div>
  </div>

  <header class="top brk">
    <div class="brand"><svg viewBox="0 0 24 24" aria-hidden="true"><g fill="#eeeeee"><rect x="10.2" y="1.2" width="3.6" height="3.6" transform="rotate(45 12 3)"/><rect x="5.7" y="5.7" width="3.6" height="3.6" transform="rotate(45 7.5 7.5)"/><rect x="14.7" y="5.7" width="3.6" height="3.6" transform="rotate(45 16.5 7.5)"/><rect x="1.2" y="10.2" width="3.6" height="3.6" transform="rotate(45 3 12)"/><rect x="10.2" y="10.2" width="3.6" height="3.6" transform="rotate(45 12 12)"/><rect x="19.2" y="10.2" width="3.6" height="3.6" transform="rotate(45 21 12)"/><rect x="5.7" y="14.7" width="3.6" height="3.6" transform="rotate(45 7.5 16.5)"/><rect x="14.7" y="14.7" width="3.6" height="3.6" transform="rotate(45 16.5 16.5)"/><rect x="10.2" y="19.2" width="3.6" height="3.6" transform="rotate(45 12 21)"/></g></svg>Nexo</div>
    <div class="nav" id="nav"><button data-sec="resumen" title="${e(t("navOverviewTitle"))}">${e(t("navOverview"))}</button><button data-sec="mapa" aria-current="page" title="${e(t("navMapTitle"))}">${e(t("navMap"))}</button><button data-sec="ajustes" title="${e(t("navSettingsTitle"))}">${e(t("navSettings"))}</button></div>
    <div class="meta"><span class="loc" id="sinc" title="${e(t("syncTitle"))}"><svg viewBox="0 0 14 14"><path d="M7 13s4.5-4.2 4.5-7.3a4.5 4.5 0 0 0-9 0C2.5 8.8 7 13 7 13z"/><circle cx="7" cy="5.8" r="1.5"/></svg><span id="sinc-t">${e(t("vaultLabel"))}</span></span><button class="actualizar" id="actualizar" title="${e(t("refreshTitle"))}" aria-label="${e(t("refreshTitle"))}"><svg viewBox="0 0 14 14"><path d="M12 7a5 5 0 1 1-1.5-3.6M12 2v3h-3"/></svg></button><span><svg viewBox="0 0 14 14"><circle cx="7" cy="7" r="5.5"/><path d="M7 4v3.2l2 1.3"/></svg><span id="reloj">--:--</span></span></div>
  </header>

  <section class="seccion brk" id="seccion" hidden aria-live="polite"></section>

  <div class="scale" id="scale" role="group" aria-label="${e(t("cameraMode"))}"><button data-z="general" aria-pressed="true" title="${e(t("modeOverviewTitle"))}">${e(t("modeOverview"))}</button><button data-z="libre" aria-pressed="false" title="${e(t("modeFreeTitle"))}">${e(t("modeFree"))}</button><button data-z="foco" aria-pressed="false" title="${e(t("modeFocusTitle"))}">${e(t("modeFocus"))}</button></div>

  <section class="unit" id="unit" hidden aria-live="polite">
    <div class="card brk">
      <div class="view" id="view"><span class="vlabel" id="vlabel"></span><button class="hide" id="hide" aria-label="${e(t("cardMinimizeAria"))}" title="${e(t("cardMinimizeTitle"))}"><svg viewBox="0 0 10 10"><path d="M2 5h6"/></svg></button><button class="hide cerrar" id="cerrar" aria-label="${e(t("cardCloseAria"))}" title="${e(t("cardCloseTitle"))}"><svg viewBox="0 0 10 10"><path d="M2.5 2.5l5 5M7.5 2.5l-5 5"/></svg></button><button class="details" id="details" title="${e(t("cardDetailsTitle"))}">${e(t("cardDetails"))} <svg width="9" height="9" viewBox="0 0 10 10" fill="none" stroke="#eee" stroke-width="1.4"><path d="M2 8l6-6M3.5 2H8v4.5"/></svg></button></div>
      <div class="idrow"><span class="chip" id="u-chip"></span><b id="u-id"></b></div>
      <div class="rows">
        <div><span class="k">${e(t("cardSkills"))}</span><span class="v" id="u-cuota"></span></div>
        <div><span class="k">${e(t("cardInstructions"))}</span><span class="v" id="u-ses"></span></div>
        <div><span class="k">${e(t("cardTool"))}</span><span class="v" id="u-ctx"></span></div>
      </div>
      <div class="tabs2" id="u-tabs"><button aria-pressed="true">${e(t("cardPerf"))}</button><button aria-pressed="false">${e(t("cardHealth"))}</button></div>
    </div>
    <div class="prog brk">
      <div class="bars"><div class="t" id="p-bars"></div><b id="p-val"></b></div>
      <p id="p-txt"></p>
    </div>
  </section>

  <button class="show brk" id="show" hidden aria-label="${e(t("cardShowAria"))}"><svg viewBox="0 0 10 10"><path d="M3.5 2l3 3-3 3"/></svg><b id="show-id"></b><span>${e(t("cardShow"))}</span></button>

  <p class="sample" id="sample">${e(t("sampleHint"))}</p>

  <section class="dock min" aria-label="${e(t("dockAria"))}">
    <div class="dtabs" role="tablist" id="dtabs"><button role="tab" data-tab="herramientas" aria-selected="true" title="${e(t("tabToolsTitle"))}">${e(t("tabTools"))}</button><button role="tab" data-tab="focos" aria-selected="false">${e(t("tabIslands"))}</button><button role="tab" data-tab="prompts" aria-selected="false">${e(t("tabSkills"))}</button><button role="tab" data-tab="estadisticas" aria-selected="false">${e(t("tabStats"))}</button><button class="dmin" id="dock-min" aria-expanded="false" aria-label="${e(t("dockShow"))}"><svg viewBox="0 0 10 10"><path d="M2 3.5l3 3 3-3"/></svg></button></div>
    <div class="dbody">
      <div class="units" id="units"></div>
      <div class="scrollbar"><button id="sl" aria-label="${e(t("scrollLeft"))}"><svg viewBox="0 0 8 8"><path d="M5.5 1L2.5 4l3 3"/></svg></button><div class="track"><div class="thumb" id="thumb"></div></div><button id="sr" aria-label="${e(t("scrollRight"))}"><svg viewBox="0 0 8 8"><path d="M2.5 1l3 3-3 3"/></svg></button></div>
    </div>
  </section>
</div>`;
}

export const TEMPLATE = template();
