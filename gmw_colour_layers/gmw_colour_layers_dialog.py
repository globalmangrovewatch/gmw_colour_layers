# -*- coding: utf-8 -*-
"""
/***************************************************************************
 GMWColourLayersDialog
                                 A QGIS plugin
 Colour a set of layers from a JSON colour template
                             -------------------
        begin                : 2026-02-09
        copyright            : (C) 2026 by Pete Bunting
        email                : petebunting@mac.com
 ***************************************************************************/

/***************************************************************************
 *                                                                         *
 *   Licensed under the Apache License, Version 2.0 (the "License");       *
 *   you may not use this file except in compliance with the License.      *
 *   You may obtain a copy of the License at                               *
 *                                                                         *
 *       http://www.apache.org/licenses/LICENSE-2.0                        *
 *                                                                         *
 *   Unless required by applicable law or agreed to in writing, software   *
 *   distributed under the License is distributed on an "AS IS" BASIS,     *
 *   WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or       *
 *   implied. See the License for the specific language governing          *
 *   permissions and limitations under the License.                        *
 *                                                                         *
 ***************************************************************************/
"""

from collections import defaultdict
import json
import os
import re

from qgis.PyQt import QtWidgets as QW
from qgis.PyQt.QtCore import QItemSelectionModel, Qt
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QMessageBox,
    QSizePolicy,
)

from qgis.core import (
    QgsLayerTreeLayer,
    QgsLayerTreeModel,
    QgsPalettedRasterRenderer,
    QgsProject,
    QgsRasterLayer,
    QgsSettings,
    QgsVectorLayer,
)
from qgis.gui import QgsLayerTreeView
from qgis.utils import iface


# Years recognised in layer names and colour tables: 1960 to 2040.
_YEAR_RE = re.compile(r"(?<!\d)(19[6-9]\d|20[0-3]\d|2040)(?!\d)")
_LAST_LUT_SETTING_KEY = "gmw_colour_layers/last_lut_path"
_LUT_CHOICE_SETTING_KEY = "gmw_colour_layers/lut_choice"

# Built-in colour tables shipped in default_luts/: (id, label, file name).
_DEFAULT_LUT_DIR = os.path.join(os.path.dirname(__file__), "default_luts")
DEFAULT_LUTS = (
    ("gmw_gain", "GMW gain (1985-2025)", "gmw_v4_1985_2025_gain_clrs_lut_v2.json"),
    ("gmw_loss", "GMW loss (1985-2025)", "gmw_v4_1985_2025_loss_clrs_lut_v2.json"),
)
_LUT_FROM_FILE = "file"


def hex_to_rgb(hex_str: str) -> tuple[int, int, int]:
    """
    Convert a hexadecimal colour string to an (R, G, B) tuple (0-255).

    For example: ``#b432be`` -> ``(180, 50, 190)``.

    :param hex_str: Input hex string of length 6, or 7 when prefixed with ``#``.
    :return: (R, G, B) tuple of integers.
    """
    if not isinstance(hex_str, str):
        raise ValueError("Colour value must be a hex string.")

    cleaned = hex_str.strip()
    if cleaned.startswith("#"):
        cleaned = cleaned[1:]

    if len(cleaned) != 6:
        raise ValueError(
            f"Invalid hex colour '{hex_str}': string must be length 6, or 7 starting with '#'."
        )

    try:
        return int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16)
    except ValueError as err:
        raise ValueError(f"Invalid hex colour '{hex_str}': {err}") from err


def extract_year(text: str):
    """Return the first year from 1960 to 2040 in ``text``, or None."""
    match = _YEAR_RE.search(text)
    return int(match.group(1)) if match else None


def read_lut_file(path: str) -> dict:
    """
    Read a colour table: a JSON object mapping text found in layer names
    (usually years) to hex colours.

    :raises OSError: if the file cannot be read.
    :raises ValueError: if the file is not a JSON object.
    """
    with open(path, "r", encoding="utf-8") as f:
        lut = json.load(f)
    if not isinstance(lut, dict):
        raise ValueError(
            "The colour table must be a JSON object mapping layer name text "
            "(such as years) to hex colours."
        )
    return lut


def parse_lut(lut: dict) -> dict:
    """
    Convert a colour table to ``{key: QColor}``.

    :raises ValueError: if a colour is not a valid hex colour.
    """
    return {str(key).strip(): QColor(*hex_to_rgb(value)) for key, value in lut.items()}


def match_colour(layer_name: str, colours: dict):
    """
    Find the colour table entry for a layer.

    A year key (1960 to 2040) matches only the layer's own year, which is the
    first year from 1960 to 2040 in its name (the year used for sorting). Any
    other key matches when the layer name contains it. When several keys
    match, the longest wins.

    :return: ``(key, QColor)``, or None when no key matches.
    """
    layer_year = extract_year(layer_name)
    candidates = [
        key
        for key in colours
        if key
        and key in layer_name
        and (not _YEAR_RE.fullmatch(key) or int(key) == layer_year)
    ]
    if not candidates:
        return None
    key = max(candidates, key=len)
    return key, colours[key]


class GMWColourLayersDialog(QW.QDialog):

    def __init__(self, parent=None):
        """Constructor."""
        super().__init__(parent)
        self.resize(420, 640)
        self.setWindowTitle("Colour Layers")

        self.mainLayout = QW.QVBoxLayout()

        self.guiLabelStep1 = QW.QLabel("1. Select Layers:")
        self.mainLayout.addWidget(self.guiLabelStep1)

        # Initialize the layer tree view backed by the active QGIS project
        self.layer_tree_view = QgsLayerTreeView(self)
        self.root = QgsProject.instance().layerTreeRoot()
        self.model = QgsLayerTreeModel(self.root)
        self.layer_tree_view.setModel(self.model)
        self.layer_tree_view.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )
        # QgsLayerTreeView turns dragging on, but this model has no draggable
        # layers. On a draggable view Qt 6 restarts the selection at every press,
        # so the slightest pointer movement during a shift-click selected only
        # the clicked layer instead of the whole range.
        self.layer_tree_view.setDragEnabled(False)
        self.mainLayout.addWidget(self.layer_tree_view)

        self.guiLabelStep2 = QW.QLabel("2. Optionally Sort Layers by Year:")
        self.mainLayout.addWidget(self.guiLabelStep2)

        self.sort_gain_button = QW.QPushButton("Sort Gain")
        self.sort_loss_button = QW.QPushButton("Sort Loss")
        sort_button_layout = QW.QHBoxLayout()
        sort_button_layout.addWidget(self.sort_gain_button)
        sort_button_layout.addWidget(self.sort_loss_button)
        self.mainLayout.addLayout(sort_button_layout)

        self.sort_gain_button.clicked.connect(self.handle_sort_gain)
        self.sort_loss_button.clicked.connect(self.handle_sort_loss)

        self.guiLabelStep3 = QW.QLabel("3. Select Colour Table:")
        self.mainLayout.addWidget(self.guiLabelStep3)

        self.lut_combo = QW.QComboBox()
        for lut_id, lut_label, _ in DEFAULT_LUTS:
            self.lut_combo.addItem(lut_label, lut_id)
        self.lut_combo.addItem("From a JSON file...", _LUT_FROM_FILE)
        self.mainLayout.addWidget(self.lut_combo)

        self.file_path_edit = QW.QLineEdit()
        self.file_path_edit.setPlaceholderText("No file selected...")
        last_lut_path = QgsSettings().value(_LAST_LUT_SETTING_KEY, "")
        has_last_file = isinstance(last_lut_path, str) and bool(last_lut_path) and os.path.isfile(last_lut_path)
        if has_last_file:
            self.file_path_edit.setText(last_lut_path)

        self.browse_button = QW.QPushButton("Browse...")
        file_row_layout = QW.QHBoxLayout()
        file_row_layout.addWidget(self.file_path_edit)
        file_row_layout.addWidget(self.browse_button)
        self.mainLayout.addLayout(file_row_layout)
        self.browse_button.clicked.connect(self.select_clrs_lut_file)

        # Restore the last choice; before 0.5.0 a colour table file was the only option.
        choice_idx = self.lut_combo.findData(QgsSettings().value(_LUT_CHOICE_SETTING_KEY, ""))
        if choice_idx < 0:
            choice_idx = self.lut_combo.findData(_LUT_FROM_FILE) if has_last_file else 0
        self.lut_combo.setCurrentIndex(choice_idx)
        self.lut_combo.currentIndexChanged.connect(self._update_file_row)
        self._update_file_row()

        self.guiLabelStep4 = QW.QLabel("4. Run to Update Layer Colours:")
        self.mainLayout.addWidget(self.guiLabelStep4)

        self.run_button = QW.QPushButton("Run")
        self.close_button = QW.QPushButton("Close")
        button_layout = QW.QHBoxLayout()
        spacer = QW.QSpacerItem(
            40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum
        )
        button_layout.addItem(spacer)
        button_layout.addWidget(self.close_button)
        button_layout.addWidget(self.run_button)
        self.mainLayout.addLayout(button_layout)

        self.run_button.clicked.connect(self.handle_run)
        self.close_button.clicked.connect(self.handle_close)
        self.run_button.setDefault(True)

        self.setLayout(self.mainLayout)

    def _update_file_row(self, *_args):
        """Enable the file path and Browse button only when reading a file."""
        from_file = self.lut_combo.currentData() == _LUT_FROM_FILE
        self.file_path_edit.setEnabled(from_file)
        self.browse_button.setEnabled(from_file)

    def select_clrs_lut_file(self):
        current_path = self.file_path_edit.text().strip()
        if current_path and os.path.exists(os.path.dirname(current_path)):
            start_dir = os.path.dirname(current_path)
        else:
            last_path = QgsSettings().value(_LAST_LUT_SETTING_KEY, "")
            start_dir = (
                os.path.dirname(last_path)
                if isinstance(last_path, str) and last_path and os.path.exists(os.path.dirname(last_path))
                else ""
            )

        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Select Colour Table File",
            start_dir,
            "JSON (*.json)",
        )

        if filename:
            self.file_path_edit.setText(filename)
            QgsSettings().setValue(_LAST_LUT_SETTING_KEY, filename)

    def sort_layers(self, gain_order: bool = False):
        selected_nodes = self.layer_tree_view.selectedNodes()
        layers_to_move = [
            n for n in selected_nodes if isinstance(n, QgsLayerTreeLayer) and n.parent() is not None
        ]

        if not layers_to_move:
            QMessageBox.information(
                self,
                "No Layers Selected",
                "Please select at least one layer to sort.",
            )
            return

        nodes_by_parent = defaultdict(list)
        for node in layers_to_move:
            nodes_by_parent[node.parent()].append(node)

        reselected_nodes = []
        for parent, group_nodes in nodes_by_parent.items():
            children = parent.children()
            insert_pos = min(children.index(n) for n in group_nodes)

            def sort_key(item):
                orig_idx, node = item
                year = extract_year(node.name())
                if year is None:
                    return (1, 0, orig_idx)
                return (0, year if gain_order else -year, orig_idx)

            ordered = [
                node for _, node in sorted(enumerate(group_nodes), key=sort_key)
            ]

            for node in ordered:
                cloned = node.clone()
                parent.insertChildNode(insert_pos, cloned)
                parent.removeChildNode(node)
                reselected_nodes.append(cloned)
                insert_pos += 1

        selection_model = self.layer_tree_view.selectionModel()
        if selection_model is not None and reselected_nodes:
            selection_model.clearSelection()
            for node in reselected_nodes:
                idx = self.layer_tree_view.node2index(node)
                if idx.isValid():
                    selection_model.select(
                        idx,
                        QItemSelectionModel.SelectionFlag.Select
                        | QItemSelectionModel.SelectionFlag.Rows,
                    )

    def handle_sort_gain(self):
        self.sort_layers(gain_order=True)

    def handle_sort_loss(self):
        self.sort_layers(gain_order=False)

    def _selected_colours(self):
        """
        Load the chosen colour table, built in or from a file.

        :return: ``{key: QColor}``, or None after telling the user what is wrong.
        """
        choice = self.lut_combo.currentData()
        if choice == _LUT_FROM_FILE:
            lut_path = self.file_path_edit.text().strip()
            if not lut_path:
                QMessageBox.warning(
                    self,
                    "No Colour Table File",
                    "Please select a JSON colour table file, or choose a built-in colour table.",
                )
                return None
            if not os.path.isfile(lut_path):
                QMessageBox.critical(
                    self,
                    "File Not Found",
                    f"Colour table file does not exist:\n{lut_path}",
                )
                return None
        else:
            lut_file = next(name for lut_id, _, name in DEFAULT_LUTS if lut_id == choice)
            lut_path = os.path.join(_DEFAULT_LUT_DIR, lut_file)

        try:
            colours = parse_lut(read_lut_file(lut_path))
        except (OSError, ValueError) as err:
            QMessageBox.critical(
                self,
                "Invalid Colour Table",
                f"Could not use the colour table '{lut_path}':\n{err}",
            )
            return None

        settings = QgsSettings()
        settings.setValue(_LUT_CHOICE_SETTING_KEY, choice)
        if choice == _LUT_FROM_FILE:
            settings.setValue(_LAST_LUT_SETTING_KEY, lut_path)
        return colours

    def handle_run(self):
        layers = self.layer_tree_view.selectedLayers()
        if not layers:
            QMessageBox.warning(
                self,
                "No Layers Selected",
                "Please select at least one layer to colour.",
            )
            return

        colours = self._selected_colours()
        if colours is None:
            return

        updated_count = 0
        for lyr in layers:
            matched_entry = match_colour(lyr.name(), colours)
            if matched_entry is None:
                continue

            clr_ref, clr_obj = matched_entry
            updated = False

            if isinstance(lyr, QgsVectorLayer):
                lyr_renderer = lyr.renderer()
                if lyr_renderer is not None and hasattr(lyr_renderer, "symbol"):
                    lyr_symbol = lyr_renderer.symbol()
                    if lyr_symbol is not None:
                        lyr_symbol.setColor(clr_obj)
                        for i in range(lyr_symbol.symbolLayerCount()):
                            lyr_symbol_layer = lyr_symbol.symbolLayer(i)
                            if hasattr(lyr_symbol_layer, "setStrokeStyle"):
                                lyr_symbol_layer.setStrokeStyle(Qt.PenStyle.NoPen)
                        updated = True

            elif isinstance(lyr, QgsRasterLayer):
                lyr_provider = lyr.dataProvider()
                if lyr_provider is not None:
                    band = 1
                    lyr_classes = [
                        QgsPalettedRasterRenderer.Class(1, clr_obj, clr_ref)
                    ]
                    lyr_renderer = QgsPalettedRasterRenderer(
                        lyr_provider, band, lyr_classes
                    )
                    lyr.setRenderer(lyr_renderer)
                    updated = True

            if updated:
                lyr_id = lyr.id()
                lyr.triggerRepaint()
                self.layer_tree_view.refreshLayerSymbology(lyr_id)
                if iface is not None and iface.layerTreeView() is not None:
                    iface.layerTreeView().refreshLayerSymbology(lyr_id)
                lyr.emitStyleChanged()
                updated_count += 1

        if updated_count == 0:
            QMessageBox.information(
                self,
                "No Matching Layers",
                "None of the selected layers has a year (1960-2040) or name text "
                "that is in the selected colour table.",
            )
        elif iface is not None and iface.messageBar() is not None:
            iface.messageBar().pushSuccess(
                "GMW Colour Layers",
                f"Updated colours for {updated_count} layer(s).",
            )

    def handle_close(self):
        self.close()

