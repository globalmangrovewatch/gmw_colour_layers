#/***************************************************************************
# GMWColourLayers
#
# Colour a set of layers from a JSON colour template
#							 -------------------
#		begin				: 2026-02-09
#		git sha				: $Format:%H$
#		copyright			: (C) 2026 by Pete Bunting
#		email				: petebunting@mac.com
# ***************************************************************************/
#
#/***************************************************************************
# *                                                                         *
# *   Licensed under the Apache License, Version 2.0 (the "License");       *
# *   you may not use this file except in compliance with the License.      *
# *   You may obtain a copy of the License at                               *
# *                                                                         *
# *       http://www.apache.org/licenses/LICENSE-2.0                        *
# *                                                                         *
# *   Unless required by applicable law or agreed to in writing, software   *
# *   distributed under the License is distributed on an "AS IS" BASIS,     *
# *   WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or       *
# *   implied. See the License for the specific language governing          *
# *   permissions and limitations under the License.                        *
# *                                                                         *
# ***************************************************************************/

# Name of the plugin folder in the package. plugins.qgis.org requires new
# plugins to use a lowercase, PEP 8 compliant name.
PLUGINNAME = gmw_colour_layers

PY_FILES = \
	__init__.py \
	gmw_colour_layers.py \
	gmw_colour_layers_dialog.py

EXTRAS = metadata.txt icon.png

# Built-in colour tables (copies of the v2 tables in ../colour_luts).
EXTRA_DIRS = default_luts

# Files from the repository root that are also shipped in the package
# (plugins.qgis.org requires a LICENSE file in the plugin folder).
ROOT_EXTRAS = ../LICENSE ../README.md

PLUGIN_UPLOAD = $(CURDIR)/plugin_upload.py

PLUGIN_VERSION := $(shell sed -n 's/^version=//p' metadata.txt)

DIST = $(CURDIR)/../dist

PACKAGE_ZIP = $(DIST)/$(PLUGINNAME)-$(PLUGIN_VERSION).zip

# QGIS profile to deploy to, relative to $(HOME). macOS QGIS 4 default; override
# for other installs, e.g. on Linux with QGIS 3:
#   make deploy QGISDIR=".local/share/QGIS/QGIS3/profiles/default"
QGISDIR ?= Library/Application Support/QGIS/QGIS4/profiles/default

DEPLOY_DIR = $(HOME)/$(QGISDIR)/python/plugins/$(PLUGINNAME)

.PHONY: default package zip deploy derase upload clean

default: package

package:
	# Build the zip to upload to plugins.qgis.org from the working tree:
	# $(DIST)/$(PLUGINNAME)-<version>.zip, holding a single $(PLUGINNAME)/
	# folder with only the files QGIS needs at runtime (no build files,
	# __pycache__ or hidden files).
	@echo
	@echo "------------------------------------"
	@echo "Creating plugin zip package."
	@echo "------------------------------------"
	rm -rf "$(DIST)/$(PLUGINNAME)" "$(PACKAGE_ZIP)"
	mkdir -p "$(DIST)/$(PLUGINNAME)"
	cp $(PY_FILES) $(EXTRAS) $(ROOT_EXTRAS) "$(DIST)/$(PLUGINNAME)"
	cp -R $(EXTRA_DIRS) "$(DIST)/$(PLUGINNAME)"
	find "$(DIST)/$(PLUGINNAME)" -name ".DS_Store" -delete
	cd "$(DIST)" && zip -9rX "$(PACKAGE_ZIP)" "$(PLUGINNAME)"
	rm -rf "$(DIST)/$(PLUGINNAME)"
	@echo "Created package: $(PACKAGE_ZIP)"

zip: package

deploy:
	# Install the plugin files into a QGIS profile for testing.
	@echo
	@echo "------------------------------------------"
	@echo "Deploying plugin to your QGIS profile."
	@echo "------------------------------------------"
	rm -rf "$(DEPLOY_DIR)"
	mkdir -p "$(DEPLOY_DIR)"
	cp -v $(PY_FILES) $(EXTRAS) $(ROOT_EXTRAS) "$(DEPLOY_DIR)"
	cp -Rv $(EXTRA_DIRS) "$(DEPLOY_DIR)"

derase:
	@echo
	@echo "-------------------------"
	@echo "Removing deployed plugin."
	@echo "-------------------------"
	rm -rf "$(DEPLOY_DIR)"

upload: package
	@echo
	@echo "-------------------------------------"
	@echo "Uploading plugin to QGIS Plugin repo."
	@echo "-------------------------------------"
	python3 $(PLUGIN_UPLOAD) "$(PACKAGE_ZIP)"

clean:
	@echo
	@echo "------------------------------------"
	@echo "Removing built plugin packages"
	@echo "------------------------------------"
	rm -rf "$(DIST)"
