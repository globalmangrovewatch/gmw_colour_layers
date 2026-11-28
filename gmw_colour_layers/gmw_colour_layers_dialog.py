# -*- coding: utf-8 -*-
"""
/***************************************************************************
 GMWColourLayersDialog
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
    Qgis,
    QgsLayerTreeLayer,
    QgsLayerTreeModel,
    QgsPalettedRasterRenderer,
    QgsProject,
    QgsSettings,
)
from qgis.gui import QgsLayerTreeView
from qgis.utils import iface


_YEAR_RE = re.compile(r"(?<!\d)(19\d{2}|20\d{2})(?!\d)")
_LAST_LUT_SETTING_KEY = "gmw_colour_layers/last_lut_path"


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

        self.guiLabelStep3 = QW.QLabel("3. Select Colours Template File:")
        self.mainLayout.addWidget(self.guiLabelStep3)

        self.file_path_edit = QW.QLineEdit()
        self.file_path_edit.setPlaceholderText("No file selected...")
        last_lut_path = QgsSettings().value(_LAST_LUT_SETTING_KEY, "")
        if isinstance(last_lut_path, str) and last_lut_path and os.path.isfile(last_lut_path):
            self.file_path_edit.setText(last_lut_path)

        self.browse_button = QW.QPushButton("Browse...")
        file_row_layout = QW.QHBoxLayout()
        file_row_layout.addWidget(self.file_path_edit)
        file_row_layout.addWidget(self.browse_button)
        self.mainLayout.addLayout(file_row_layout)
        self.browse_button.clicked.connect(self.select_clrs_lut_file)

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
            "Select Colours LUT File",
            start_dir,
            "JSON (*.json)",
        )

        if filename:
            self.file_path_edit.setText(filename)
            QgsSettings().setValue(_LAST_LUT_SETTING_KEY, filename)

    @staticmethod
    def _extract_year(layer_name: str):
        match = _YEAR_RE.search(layer_name)
        return int(match.group(1)) if match else None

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
                year = self._extract_year(node.name())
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

    def handle_run(self):
        layers = self.layer_tree_view.selectedLayers()
        if not layers:
            QMessageBox.warning(
                self,
                "No Layers Selected",
                "Please select at least one layer to colour.",
            )
            return

        clr_lut_path = self.file_path_edit.text().strip()
        if not clr_lut_path:
            QMessageBox.warning(
                self,
                "No Colours LUT Selected",
                "Please select a JSON colours template file.",
            )
            return

        if not os.path.isfile(clr_lut_path):
            QMessageBox.critical(
                self,
                "File Not Found",
                f"Colours LUT file does not exist:\n{clr_lut_path}",
            )
            return

        try:
            with open(clr_lut_path, "r", encoding="utf-8") as f:
                clrs_lut = json.load(f)
        except (OSError, json.JSONDecodeError) as err:
            QMessageBox.critical(
                self,
                "Failed to Load Colours LUT",
                f"Could not read JSON file '{clr_lut_path}':\n{err}",
            )
            return

        if not isinstance(clrs_lut, dict):
            QMessageBox.critical(
                self,
                "Invalid Colours LUT",
                "The colours LUT JSON file must contain a JSON object mapping layer patterns to hex colours.",
            )
            return

        QgsSettings().setValue(_LAST_LUT_SETTING_KEY, clr_lut_path)

        parsed_lut = []
        try:
            for clr_ref, hex_val in clrs_lut.items():
                clr_r, clr_g, clr_b = hex_to_rgb(hex_val)
                parsed_lut.append((str(clr_ref), QColor(clr_r, clr_g, clr_b)))
        except ValueError as err:
            QMessageBox.critical(
                self,
                "Invalid Colour Entry",
                str(err),
            )
            return

        # Match longest key first to avoid shorter keys shadowing more specific ones
        parsed_lut.sort(key=lambda item: len(item[0]), reverse=True)

        updated_count = 0
        for lyr in layers:
            lyr_name = lyr.name()
            matched_entry = next(
                ((ref, clr) for ref, clr in parsed_lut if ref in lyr_name),
                None,
            )
            if matched_entry is None:
                continue

            clr_ref, clr_obj = matched_entry
            updated = False

            if lyr.type() == Qgis.LayerType.Vector:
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

            elif lyr.type() == Qgis.LayerType.Raster:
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
                "None of the selected layer names matched keys in the selected colours LUT.",
            )
        elif iface is not None and iface.messageBar() is not None:
            iface.messageBar().pushSuccess(
                "GMW Colour Layers",
                f"Updated colours for {updated_count} layer(s).",
            )

    def handle_close(self):
        self.close()

