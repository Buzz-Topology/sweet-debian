import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

// GNOME picks the entry whose shape is closest to the space it has. Keep rows * columns the same in every
// entry, or apps move to other pages when the phone is rotated.
const GRID_MODES = [
    {rows: 4, columns: 3}, // portrait
    {rows: 2, columns: 6}, // landscape
];

// At 200% scale the next larger icon size misses GNOME's own limit by 3 points. This much is allowed.
const SLACK = 4;

export default class SweetAppGrid extends Extension {
    enable() {
        const layout = this._getGrid()?.layout_manager;
        if (!layout)
            return;

        // GNOME places the apps when the list first opens, before it has picked an entry, so the page size has
        // to be right by then
        layout.rows_per_page = GRID_MODES[0].rows;
        layout.columns_per_page = GRID_MODES[0].columns;

        const findBestIconSize = layout._findBestIconSize;
        if (findBestIconSize) {
            layout._findBestIconSize = function () {
                this._pageWidth += SLACK;
                this._pageHeight += SLACK;
                try {
                    return findBestIconSize.call(this);
                } finally {
                    this._pageWidth -= SLACK;
                    this._pageHeight -= SLACK;
                }
            };
        }

        this._setModes(GRID_MODES);
        layout._updatePages?.(); // moves apps that no longer fit to the next page
    }

    disable() {
        const layout = this._getGrid()?.layout_manager;
        if (!layout)
            return;
        delete layout._findBestIconSize;
        this._setModes(null); // GNOME's own grid
    }

    _getGrid() {
        const grid = Main.overview._overview?.controls?.appDisplay?._grid;
        if (grid?.setGridModes)
            return grid;
        console.warn('Sweet app grid: GNOME has changed, so the app grid stays as it is');
        return null;
    }

    _setModes(modes) {
        const grid = this._getGrid();
        grid._currentMode = -1; // otherwise GNOME skips an entry with the same number as the old one
        grid.layout_manager._pageWidth = 0; // makes GNOME work out the icon size again
        grid.setGridModes(modes);
    }
}
