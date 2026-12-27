import Clutter from 'gi://Clutter';
import GObject from 'gi://GObject';
import Shell from 'gi://Shell';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const DOCK = 'dash-to-dock@micxgx.gmail.com';
const CORNER_WIDTH = 90; // how far from the left or right edge a swipe may start
const CORNER_HEIGHT = 40; // how far from the bottom edge it may start
const DISTANCE = 50; // how far it has to go, up or towards the middle

const CornerSwipe = GObject.registerClass({
    Signals: {'swiped': {}, 'pressed': {param_types: [GObject.TYPE_DOUBLE, GObject.TYPE_DOUBLE]}},
}, class SweetCornerSwipe extends Clutter.Action {
    vfunc_handle_event(event) {
        const type = event.type();
        if (type === Clutter.EventType.BUTTON_PRESS || type === Clutter.EventType.TOUCH_BEGIN)
            this.emit('pressed', ...event.get_coords());

        if (type === Clutter.EventType.TOUCH_BEGIN) {
            this._begin(event);
        } else if (this._slot !== undefined && event.get_event_sequence()?.get_slot() === this._slot) {
            if (type === Clutter.EventType.TOUCH_UPDATE)
                return this._update(event);
            if (type === Clutter.EventType.TOUCH_END || type === Clutter.EventType.TOUCH_CANCEL)
                this.reset();
        }
        return Clutter.EVENT_PROPAGATE;
    }

    vfunc_sequence_cancelled(_device, sequence) {
        if (this._slot !== undefined && sequence?.get_slot() === this._slot)
            this.reset();
    }

    _begin(event) {
        if (this._slot !== undefined) { // a second finger: not a swipe
            this.reset();
            return;
        }
        if (Main.actionMode !== Shell.ActionMode.NORMAL)
            return;
        const [x, y] = event.get_coords();
        const m = Main.layoutManager.primaryMonitor;
        const left = x < m.x + CORNER_WIDTH;
        const right = x > m.x + m.width - CORNER_WIDTH;
        if (!(left || right) || y < m.y + m.height - CORNER_HEIGHT)
            return;

        this._slot = event.get_event_sequence().get_slot();
        this._start = [x, y];
        this._inwards = left ? 1 : -1;
        // GNOME shows its keyboard on a swipe up from anywhere along the bottom edge. Not from the corners.
        // While the keyboard is open, GNOME has turned that swipe off itself, so leave it alone then.
        const keyboardSwipe = global.stage.get_action('osk');
        if (keyboardSwipe?.enabled) {
            keyboardSwipe.enabled = false;
            this._keyboardSwipe = keyboardSwipe;
        }
    }

    _update(event) {
        const [x, y] = event.get_coords();
        if (Math.max(this._start[1] - y, (x - this._start[0]) * this._inwards) < DISTANCE)
            return Clutter.EVENT_PROPAGATE;
        this.reset();
        this.emit('swiped');
        return Clutter.EVENT_STOP; // takes the touch away from the app below
    }

    reset() {
        this._slot = undefined;
        if (this._keyboardSwipe)
            this._keyboardSwipe.enabled = true;
        this._keyboardSwipe = null;
    }
});

export default class SweetCornerDock extends Extension {
    enable() {
        this._getDock(); // loads it, for the first swipe
        this._swipe = new CornerSwipe();
        Main.extensionManager.connectObject('extension-state-changed', () => this._getDock(), this);
        this._swipe.connect('swiped', () => {
            const dock = this._getDock();
            if (!dock)
                return;
            dock._show();
            this._open = true;
        });
        this._swipe.connect('pressed', (_swipe, x, y) => {
            if (!this._open)
                return;
            const dock = this._getDock();
            const [left, top] = dock?._box.get_transformed_position() ?? [0, 0];
            const [width, height] = dock?._box.get_transformed_size() ?? [0, 0];
            if (x >= left && x < left + width && y >= top && y < top + height)
                return;
            this._close();
        });
        global.stage.add_action_full('sweet-corner-dock', Clutter.EventPhase.CAPTURE, this._swipe);
        // Opening or switching to an app also closes the dock
        global.display.connectObject('notify::focus-window', () => this._close(), this);
        Main.overview.connectObject('showing', () => (this._open = false), this);
    }

    disable() {
        global.display.disconnectObject(this);
        Main.overview.disconnectObject(this);
        Main.extensionManager.disconnectObject(this);
        this._close();
        this._swipe.reset();
        global.stage.remove_action(this._swipe);
        this._swipe = null;
    }

    _close() {
        if (this._open && !Main.overview.visible)
            this._getDock()?._hide();
        this._open = false;
    }

    _getDock() {
        const extension = Main.extensionManager.lookup(DOCK);
        if (extension?.state !== 1) // 1 = active
            return null;
        // The same file Dash to Dock runs from, so this is its own running copy
        import(extension.dir.get_child('docking.js').get_uri())
            .then(module => (this._docking = module)).catch(logError);
        return this._docking?.DockManager.getDefault()?.mainDock ?? null;
    }
}
