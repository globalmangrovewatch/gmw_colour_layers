# -*- coding: utf-8 -*-
"""
/***************************************************************************
 GMWColourLayersDialog
"""

import json

from qgis.PyQt import QtCore, QtGui
from qgis.PyQt import QtWidgets as QW
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import QAbstractItemView, QFileDialog, QSizePolicy

from qgis.core import QgsLayerTreeLayer, QgsLayerTreeModel, QgsPalettedRasterRenderer, QgsProject
from qgis.gui import QgsLayerTreeView
import qgis.utils
from qgis.utils import iface


def hex_to_rgb(hex_str: str) -> (int, int, int):
    """
    A function which converts an hexadecimal colour representation to RGB values
    between 0 and 255.

    For example: #b432be is equal to: 180, 50, 190

    :param hex_str: Input hex string which can be either 7 or 6 characters long.
                    If 7 characters then the first character will be a #.
    :return: R, G, B tuple
    """
    if hex_str[0] == "#":
        hex_str = hex_str[1:]
    if len(hex_str) != 6:
        raise ValueError(
            "String must be of length 6 or 7 if starting with #"
        )

    r_hex = hex_str[0:2]
    g_hex = hex_str[2:4]
    b_hex = hex_str[4:6]
    return int(r_hex, 16), int(g_hex, 16), int(b_hex, 16)


class GMWColourLayersDialog(QW.QDialog):
    
    def __init__(self, parent=None):
        """Constructor."""
        super().__init__(parent)
        # Set window size. 
        self.resize(420, 640)

        # Set window title  
        self.setWindowTitle("Colour Layers") 
        
        # Create mainLayout
        self.mainLayout = QW.QVBoxLayout()
        
        self.guiLabelStep1 = QW.QLabel()
        self.guiLabelStep1.setText("1. Select Vector Layers:")
        self.mainLayout.addWidget(self.guiLabelStep1)
        
        # Initialize the view
        self.layer_tree_view = QgsLayerTreeView(self)
        
        # Get the root of the actual QGIS layer tree
        self.root = QgsProject.instance().layerTreeRoot()
        
        # Create the model based on the root
        self.model = QgsLayerTreeModel(self.root)
        
        # Set the model to the view
        self.layer_tree_view.setModel(self.model)
        
        # Enable multi-selection (Qt 6 enum format)
        self.layer_tree_view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        
        self.mainLayout.addWidget(self.layer_tree_view)
        
        self.guiLabelStep2 = QW.QLabel()
        self.guiLabelStep2.setText("2. Optionally Sort Layers by Year:")
        self.mainLayout.addWidget(self.guiLabelStep2)
        
        self.sort_gain_button = QW.QPushButton("Sort Gain")
        self.sort_loss_button = QW.QPushButton("Sort Loss")
        sort_button_layout = QW.QHBoxLayout()
        
        sort_button_layout.addWidget(self.sort_gain_button)
        sort_button_layout.addWidget(self.sort_loss_button)
        
        self.mainLayout.addLayout(sort_button_layout)
        self.sort_gain_button.clicked.connect(self.handle_sort_gain)
        self.sort_loss_button.clicked.connect(self.handle_sort_loss)
        
        self.guiLabelStep3 = QW.QLabel()
        self.guiLabelStep3.setText("3. Select Colours Template File:")
        self.mainLayout.addWidget(self.guiLabelStep3)
        
        self.file_path_edit = QW.QLineEdit()
        self.file_path_edit.setPlaceholderText("No file selected...")
        self.browse_button = QW.QPushButton("Browse...")
        
        # Create a horizontal layout for the input row
        file_row_layout = QW.QHBoxLayout()
        file_row_layout.addWidget(self.file_path_edit)
        file_row_layout.addWidget(self.browse_button)
        
        self.mainLayout.addLayout(file_row_layout)
        
        # Connect the button to the logic
        self.browse_button.clicked.connect(self.select_clrs_lut_file)
        
        self.guiLabelStep4 = QW.QLabel()
        self.guiLabelStep4.setText("4. Run to Update Layer Colours:")
        self.mainLayout.addWidget(self.guiLabelStep4)
        
        self.run_button = QW.QPushButton("Run")
        self.close_button = QW.QPushButton("Close")
        button_layout = QW.QHBoxLayout()
        spacer = QW.QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        button_layout.addItem(spacer)
        
        button_layout.addWidget(self.close_button)
        button_layout.addWidget(self.run_button)
        
        self.mainLayout.addLayout(button_layout)
        self.run_button.clicked.connect(self.handle_run)
        self.close_button.clicked.connect(self.handle_close)
        
        # Make the Run button respond to the 'Enter' key
        self.run_button.setDefault(True)
        
        self.setLayout(self.mainLayout)
        
    def get_selected_layers(self):
        # Get all selected nodes (could be layers or groups)
        selected_nodes = self.layer_tree_view.selectedNodes()
        
        layers = []
        for node in selected_nodes:
            # Check if the node is a layer (not a group)
            if isinstance(node, QgsLayerTreeLayer):
                layers.append(node.layer())
                
        return layers
        
    def select_clrs_lut_file(self):
        # Open the file dialog
        filename, _ = QFileDialog.getOpenFileName(
            self, 
            "Select Colours LUT File", 
            "", 
            "JSON (*.json)"
        )
        
        if filename:
            self.file_path_edit.setText(filename)
    
    def sort_layers(self, gain_order=False):        
        root = QgsProject.instance().layerTreeRoot()
        
        # Get selected nodes from tree view
        selected_nodes = self.layer_tree_view.selectedNodes()
        
        # Filter for layer nodes
        layers_to_move = [n for n in selected_nodes if isinstance(n, QgsLayerTreeLayer)]
        
        if not layers_to_move:
            return
            
        indices = [root.childNodeIndex(n) for n in layers_to_move if n.parent() == root]
        
        if not indices:
            insert_pos = 0 
        else:
            insert_pos = min(indices)
            
        years = list(range(1985, 2030, 1))
        
        node_dict = dict()
        for lyr in layers_to_move:
            for year in years:
                if f"{year}" in lyr.name():
                    node_dict[year] = lyr
                    break
        
        sorted_selection = list()
        if gain_order: # Order for Gain
            for year in years:
                if year in node_dict:
                    sorted_selection.append(node_dict[year])
        else: # Order for Loss
            years.reverse()
            for year in years:
                if year in node_dict:
                    sorted_selection.append(node_dict[year])
            
        # Remove and Re-insert
        for node in sorted_selection:
            cloned = node.clone()
            parent = node.parent()
            parent.insertChildNode(insert_pos, cloned)
            parent.removeChildNode(node)
            insert_pos += 1
    
    def handle_sort_gain(self):
        self.sort_layers(gain_order=True)
        
    def handle_sort_loss(self):
        self.sort_layers(gain_order=False)
    
    def handle_run(self):
        # Access the layers and file path:
        layers = self.layer_tree_view.selectedLayers()
        clr_lut_path = self.file_path_edit.text()
        
        if not clr_lut_path:
            return

        # Open the colours LUT file.
        with open(clr_lut_path) as f:
            clrs_lut = json.load(f)
            
            # Iterate the colours
            for clr_ref in clrs_lut:
                # Create the colour
                clr_r, clr_g, clr_b = hex_to_rgb(clrs_lut[clr_ref])
                clr_obj = QColor(clr_r, clr_g, clr_b)
                # Iterate the layers and find any which match clr_ref
                for lyr in layers:
                    lyr_name = lyr.id()
                    if clr_ref in lyr_name:
                        if lyr.type() == lyr.VectorLayer:
                            lyr_renderer = lyr.renderer()
                            lyr_symbol = lyr_renderer.symbol()
                            
                            # Apply the colour to the symbol
                            if lyr_symbol:
                                lyr_symbol.setColor(clr_obj)
                                for i in range(lyr_symbol.symbolLayerCount()):
                                    lyr_symbol_layer = lyr_symbol.symbolLayer(i)
                                    # Set the stroke style to NoPen (Qt 6 enum format)
                                    lyr_symbol_layer.setStrokeStyle(Qt.PenStyle.NoPen)
                                
                        elif lyr.type() == lyr.RasterLayer:
                            lyr_provider = lyr.dataProvider()
                            band = 1
                            lyr_classes = [QgsPalettedRasterRenderer.Class(1, clr_obj, clr_ref)]
                            lyr_renderer = QgsPalettedRasterRenderer(lyr_provider, band, lyr_classes)
                            lyr.setRenderer(lyr_renderer)
                                
                        # Notify the layer and canvas of the change
                        lyr.triggerRepaint()
            
                        # Refresh layer TOC items
                        self.layer_tree_view.refreshLayerSymbology(lyr_name)
                        iface.layerTreeView().refreshLayerSymbology(lyr_name)
                        lyr.emitStyleChanged()
        
    def handle_close(self):
        self.close()

