/* Cámara V3: lógica pura (sin three.js ni DOM), probable sin navegador gráfico.
   Estado = órbita alrededor de un objetivo: { target, r, theta, phi }. La cámara está en
   target + r·(sin φ · sin θ, cos φ, sin φ · cos θ). Cada operación cambia la meta; actualizar() se acerca con suavizado.
   Modos: "general" (encuadra todo), "libre" (sin movimientos automáticos), "foco" (orbita un elemento). */

export const LIMITES = { rMin: 22, rMax: 3400, phiMin: 0.1, phiMax: 1.48, yMin: 0, yMax: 320 };
const FOV = 34 * Math.PI / 180;

export function crearCamara(vista, caja) {
  const goal = { target: [...vista.target], r: vista.r, theta: vista.theta, phi: vista.phi };
  const cl = (v, a, b) => Math.max(a, Math.min(b, v));
  const [x0, z0, x1, z1] = caja;
  let modo = "general";

  function acotar() {
    goal.r = cl(goal.r, LIMITES.rMin, LIMITES.rMax);
    goal.phi = cl(goal.phi, LIMITES.phiMin, LIMITES.phiMax);
    goal.target[0] = cl(goal.target[0], x0 - 300, x1 + 300);
    goal.target[2] = cl(goal.target[2], z0 - 300, z1 + 300);
    goal.target[1] = cl(goal.target[1], LIMITES.yMin, LIMITES.yMax);
  }
  // ejes horizontales de la vista: derecha y adelante (hacia donde mira la cámara)
  const ejes = () => ({ der: [Math.cos(goal.theta), -Math.sin(goal.theta)], ade: [-Math.sin(goal.theta), -Math.cos(goal.theta)] });

  const api = {
    vista, goal,
    get modo() { return modo; },
    set modo(m) { modo = m; },
    orbitar(dx, dy) { goal.theta -= dx * 0.006; goal.phi -= dy * 0.004; acotar(); },
    /* desplazar en el plano del suelo, en píxeles de pantalla: el mundo sigue al cursor */
    desplazar(dxPx, dyPx, altoPx = 800) {
      const k = 2 * goal.r * Math.tan(FOV / 2) / Math.max(200, altoPx), { der, ade } = ejes();
      goal.target[0] += (-der[0] * dxPx + ade[0] * dyPx / Math.max(0.35, Math.cos(goal.phi) + 0.2)) * k;
      goal.target[2] += (-der[1] * dxPx + ade[1] * dyPx / Math.max(0.35, Math.cos(goal.phi) + 0.2)) * k;
      acotar();
    },
    /* teclado: adelante/derecha en fracciones de la distancia; arriba en unidades */
    mover(adelante, derecha, arriba, dt) {
      const v = goal.r * 0.9 * dt, { der, ade } = ejes();
      goal.target[0] += (ade[0] * adelante + der[0] * derecha) * v;
      goal.target[2] += (ade[1] * adelante + der[1] * derecha) * v;
      goal.target[1] += arriba * Math.max(30, goal.r * 0.35) * dt;
      acotar();
    },
    girar(d) { goal.theta += d; },
    inclinar(d) { goal.phi += d; acotar(); },
    /* acercar (f < 1) o alejar (f > 1); con punto, el punto bajo el cursor queda quieto */
    acercar(f, punto) {
      const r0 = goal.r; goal.r = cl(goal.r * f, LIMITES.rMin, LIMITES.rMax);
      const k = 1 - goal.r / r0;
      if (punto) { goal.target[0] += (punto[0] - goal.target[0]) * k; goal.target[2] += (punto[2] - goal.target[2]) * k; }
      acotar();
    },
    /* encuadrar una caja [x0, y0, z0, x1, y1, z1] completa en pantalla */
    encuadrar(c, opciones = {}) {
      const cx = (c[0] + c[3]) / 2, cy = (c[1] + c[4]) / 2, cz = (c[2] + c[5]) / 2;
      const radio = Math.hypot(c[3] - c[0], c[4] - c[1], c[5] - c[2]) / 2;
      goal.target = [cx, opciones.y ?? cy, cz];
      goal.r = cl(radio / Math.sin(FOV / 2) * (opciones.margen ?? 1.05), LIMITES.rMin, LIMITES.rMax);
      if (opciones.phi !== undefined) goal.phi = opciones.phi;
      if (opciones.theta !== undefined) goal.theta = opciones.theta;
      acotar();
    },
    /* un paso de suavizado; devuelve true si la cámara se movió */
    actualizar(instantaneo = false) {
      let mv = false;
      const f = instantaneo ? 1 : 0.14;
      for (const k of ["r", "theta", "phi"]) { const d = goal[k] - vista[k]; if (Math.abs(d) > 1e-4) { vista[k] += d * f; mv = true; } else vista[k] = goal[k]; }
      for (let i = 0; i < 3; i++) { const d = goal.target[i] - vista.target[i]; if (Math.abs(d) > 0.02) { vista.target[i] += d * f; mv = true; } else vista.target[i] = goal.target[i]; }
      return mv;
    },
    posicion(v = vista) { return [v.target[0] + v.r * Math.sin(v.phi) * Math.sin(v.theta), v.target[1] + v.r * Math.cos(v.phi), v.target[2] + v.r * Math.sin(v.phi) * Math.cos(v.theta)]; }
  };
  return api;
}
