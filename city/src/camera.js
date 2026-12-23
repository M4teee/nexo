/* Camera V3: pure logic (no three.js or DOM), testable without a graphical browser.
   State = orbit around a target: { target, r, theta, phi }. The camera is at
   target + r·(sin φ · sin θ, cos φ, sin φ · cos θ). Each operation changes the goal; update() approaches it smoothly.
   Modes: "general" (frames everything), "libre" (free: no automatic movement), "foco" (orbits one element). */

export const LIMITS = { rMin: 22, rMax: 3400, phiMin: 0.1, phiMax: 1.48, yMin: 0, yMax: 320 };
const FOV = 34 * Math.PI / 180;

export function createCamera(view, bounds) {
  const goal = { target: [...view.target], r: view.r, theta: view.theta, phi: view.phi };
  const cl = (v, a, b) => Math.max(a, Math.min(b, v));
  const [x0, z0, x1, z1] = bounds;
  let mode = "general";

  function clampGoal() {
    goal.r = cl(goal.r, LIMITS.rMin, LIMITS.rMax);
    goal.phi = cl(goal.phi, LIMITS.phiMin, LIMITS.phiMax);
    goal.target[0] = cl(goal.target[0], x0 - 300, x1 + 300);
    goal.target[2] = cl(goal.target[2], z0 - 300, z1 + 300);
    goal.target[1] = cl(goal.target[1], LIMITS.yMin, LIMITS.yMax);
  }
  // horizontal axes of the view: right and forward (where the camera looks)
  const axes = () => ({ rightDir: [Math.cos(goal.theta), -Math.sin(goal.theta)], forwardDir: [-Math.sin(goal.theta), -Math.cos(goal.theta)] });

  const api = {
    view, goal,
    get mode() { return mode; },
    set mode(m) { mode = m; },
    orbit(dx, dy) { goal.theta -= dx * 0.006; goal.phi -= dy * 0.004; clampGoal(); },
    /* pan on the ground plane, in screen pixels: the world follows the cursor */
    panBy(dxPx, dyPx, heightPx = 800) {
      const k = 2 * goal.r * Math.tan(FOV / 2) / Math.max(200, heightPx), { rightDir, forwardDir } = axes();
      goal.target[0] += (-rightDir[0] * dxPx + forwardDir[0] * dyPx / Math.max(0.35, Math.cos(goal.phi) + 0.2)) * k;
      goal.target[2] += (-rightDir[1] * dxPx + forwardDir[1] * dyPx / Math.max(0.35, Math.cos(goal.phi) + 0.2)) * k;
      clampGoal();
    },
    /* keyboard: forward/right as fractions of the distance; up in units */
    move(forward, right, up, dt) {
      const v = goal.r * 0.9 * dt, { rightDir, forwardDir } = axes();
      goal.target[0] += (forwardDir[0] * forward + rightDir[0] * right) * v;
      goal.target[2] += (forwardDir[1] * forward + rightDir[1] * right) * v;
      goal.target[1] += up * Math.max(30, goal.r * 0.35) * dt;
      clampGoal();
    },
    turn(d) { goal.theta += d; },
    tilt(d) { goal.phi += d; clampGoal(); },
    /* zoom in (f < 1) or out (f > 1); with a point, the point under the cursor stays still */
    zoomBy(f, point) {
      const r0 = goal.r; goal.r = cl(goal.r * f, LIMITS.rMin, LIMITS.rMax);
      const k = 1 - goal.r / r0;
      if (point) { goal.target[0] += (point[0] - goal.target[0]) * k; goal.target[2] += (point[2] - goal.target[2]) * k; }
      clampGoal();
    },
    /* fit a whole box [x0, y0, z0, x1, y1, z1] on screen */
    frameBox(c, options = {}) {
      const cx = (c[0] + c[3]) / 2, cy = (c[1] + c[4]) / 2, cz = (c[2] + c[5]) / 2;
      const radius = Math.hypot(c[3] - c[0], c[4] - c[1], c[5] - c[2]) / 2;
      goal.target = [cx, options.y ?? cy, cz];
      goal.r = cl(radius / Math.sin(FOV / 2) * (options.margin ?? 1.05), LIMITS.rMin, LIMITS.rMax);
      if (options.phi !== undefined) goal.phi = options.phi;
      if (options.theta !== undefined) goal.theta = options.theta;
      clampGoal();
    },
    /* one smoothing step; returns true if the camera moved */
    update(instant = false) {
      let mv = false;
      const f = instant ? 1 : 0.14;
      for (const k of ["r", "theta", "phi"]) { const d = goal[k] - view[k]; if (Math.abs(d) > 1e-4) { view[k] += d * f; mv = true; } else view[k] = goal[k]; }
      for (let i = 0; i < 3; i++) { const d = goal.target[i] - view.target[i]; if (Math.abs(d) > 0.02) { view.target[i] += d * f; mv = true; } else view.target[i] = goal.target[i]; }
      return mv;
    },
    position(v = view) { return [v.target[0] + v.r * Math.sin(v.phi) * Math.sin(v.theta), v.target[1] + v.r * Math.cos(v.phi), v.target[2] + v.r * Math.sin(v.phi) * Math.cos(v.theta)]; }
  };
  return api;
}
