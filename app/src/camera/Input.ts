import { MOVEMENT } from '../config/experience';
import type { CameraRig } from './CameraRig';

/**
 * Desktop, keyboard and touch input (DESIGN_BIBLE §6).
 *  wheel / trackpad ........ walk forward & back
 *  drag ..................... look around
 *  W S / ↑ ↓ ................ walk (Shift: faster)
 *  A D / ← → ................ look left & right;  R F / PgUp PgDn: look up & down
 *  touch: swipe up/down walk · swipe sideways look · two fingers look up/down
 *  click / tap a sign or building → its project
 */
export interface InputHooks {
  enabled: () => boolean;
  onPick: (x: number, y: number) => void;
  onKey: (e: KeyboardEvent) => boolean; // return true if handled by the app shell
  onActivity: () => void;
}

export class Input {
  private keys = new Set<string>();
  private drag: { id: number; x: number; y: number; sx: number; sy: number; axis: 'none' | 'look' | 'walk'; type: string; moved: number; label: boolean } | null = null;
  private touches = new Map<number, { x: number; y: number }>();

  constructor(private el: HTMLElement, private rig: CameraRig, private hooks: InputHooks) {
    // the wheel walks wherever the pointer is (over labels and the HUD too), except over scrollable panels
    window.addEventListener('wheel', this.onWheel, { passive: false });
    el.addEventListener('pointerdown', this.onDown);
    // a drag may also start on a floating label (they sit in front of the scene); a plain click still opens it
    window.addEventListener('pointerdown', (e) => {
      if ((e.target as HTMLElement | null)?.closest?.('#labels .label')) this.onDown(e);
    });
    window.addEventListener('pointermove', this.onMove);
    window.addEventListener('pointerup', this.onUp);
    window.addEventListener('pointercancel', this.onUp);
    window.addEventListener('keydown', this.onKeyDown);
    window.addEventListener('keyup', (e) => this.keys.delete(e.code));
    window.addEventListener('blur', () => this.keys.clear());
  }

  private onWheel = (e: WheelEvent) => {
    if (!this.hooks.enabled()) return;
    const t = e.target as HTMLElement | null;
    if (t && t !== this.el && t.closest?.('#panel, .overlay, .text-edition, #notice')) return;
    e.preventDefault();
    const unit = e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? innerHeight : 1;
    const dy = e.deltaY * unit;
    const dx = e.deltaX * unit;
    if (Math.abs(dx) > Math.abs(dy) * 1.5) this.rig.look(dx * 0.6, 0);
    else this.rig.nudge((dy / 100) * MOVEMENT.wheelMetres); // scroll down walks on, as a page reads on
    this.hooks.onActivity();
  };

  private onDown = (e: PointerEvent) => {
    if (!this.hooks.enabled()) return;
    this.touches.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (this.drag) return;
    const label = e.target !== this.el;
    if (!label) this.el.setPointerCapture?.(e.pointerId);
    this.drag = { id: e.pointerId, x: e.clientX, y: e.clientY, sx: e.clientX, sy: e.clientY, axis: 'none', type: e.pointerType, moved: 0, label };
    this.el.classList.add('is-dragging');
    this.hooks.onActivity();
  };

  private onMove = (e: PointerEvent) => {
    const t = this.touches.get(e.pointerId);
    if (this.touches.size >= 2 && t) {
      // two-finger vertical drag → look up / down
      const dy = e.clientY - t.y;
      this.rig.look(0, dy * 0.5);
      t.x = e.clientX;
      t.y = e.clientY;
      return;
    }
    if (t) {
      t.x = e.clientX;
      t.y = e.clientY;
    }
    const d = this.drag;
    if (!d || d.id !== e.pointerId) return;
    const dx = e.clientX - d.x;
    const dy = e.clientY - d.y;
    d.x = e.clientX;
    d.y = e.clientY;
    d.moved += Math.abs(dx) + Math.abs(dy);
    if (d.type === 'touch') {
      if (d.axis === 'none' && d.moved > 10) d.axis = Math.abs(e.clientY - d.sy) > Math.abs(e.clientX - d.sx) ? 'walk' : 'look';
      if (d.axis === 'walk') this.rig.nudge(-dy * 0.14); // swipe up walks on, as a page scrolls
      else if (d.axis === 'look') this.rig.look(-dx * 1.1, 0);
    } else {
      this.rig.look(-dx, -dy);
    }
    this.hooks.onActivity();
  };

  private onUp = (e: PointerEvent) => {
    this.touches.delete(e.pointerId);
    const d = this.drag;
    if (!d || d.id !== e.pointerId) return;
    this.drag = null;
    this.el.classList.remove('is-dragging');
    if (d.moved < 6 && e.type === 'pointerup' && !d.label) this.hooks.onPick(e.clientX, e.clientY);
    // a look-drag that began on a label must not end as a click on it
    if (d.label && d.moved >= 6) {
      const swallow = (ev: Event) => {
        ev.stopPropagation();
        ev.preventDefault();
      };
      window.addEventListener('click', swallow, { capture: true, once: true });
      setTimeout(() => window.removeEventListener('click', swallow, { capture: true }), 0);
    }
  };

  private onKeyDown = (e: KeyboardEvent) => {
    if (this.hooks.onKey(e)) return;
    if (!this.hooks.enabled()) return;
    const tag = (e.target as HTMLElement)?.tagName;
    if (tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA') return;
    const movement = ['KeyW', 'KeyS', 'KeyA', 'KeyD', 'KeyR', 'KeyF', 'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'PageUp', 'PageDown', 'ShiftLeft', 'ShiftRight'];
    if (movement.includes(e.code)) {
      // arrow keys on a focused button still navigate the city, not the page
      if (e.code.startsWith('Arrow') || e.code.startsWith('Page')) e.preventDefault();
      this.keys.add(e.code);
      this.hooks.onActivity();
    }
  };

  /** per-frame continuous key input */
  update(dt: number): void {
    if (!this.hooks.enabled()) {
      this.rig.setWalk(0, false);
      return;
    }
    const k = this.keys;
    const fwd = (k.has('KeyW') || k.has('ArrowUp') ? 1 : 0) - (k.has('KeyS') || k.has('ArrowDown') ? 1 : 0);
    const run = k.has('ShiftLeft') || k.has('ShiftRight');
    this.rig.setWalk(fwd, run);
    const yaw = (k.has('KeyA') || k.has('ArrowLeft') ? 1 : 0) - (k.has('KeyD') || k.has('ArrowRight') ? 1 : 0);
    const pitch = (k.has('KeyR') || k.has('PageUp') ? 1 : 0) - (k.has('KeyF') || k.has('PageDown') ? 1 : 0);
    if (yaw || pitch) this.rig.lookKeys(yaw, pitch, dt);
  }
}
