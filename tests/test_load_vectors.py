import nose2
import os.path
from pathlib import Path
from tempfile import TemporaryDirectory

from qgis.core import (QgsApplication,
                       QgsProject)
from qgis.testing import unittest, start_app
from qgis.testing.mocked import get_iface

from LoadThemAll.LoadThemAll import LoadThemAll
from LoadThemAll.core.Enums import EnumLoadThemAllResult
from LoadThemAll.core.Filter import (FilterList,
                                     AlphanumericFilter)
from LoadThemAll.core.LoadFiles import LoadVectors
from LoadThemAll.core.QGISLayerTree import QGISLayerTree
from tests.utils import get_configuration

start_app()


class TestLoadVectors(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        print('\nINFO: Set up test_load_vectors')
        cls.plugin = LoadThemAll(get_iface(), with_gui=False)
        cls.project = QgsProject.instance()

    def test_load_vectors(self):
        configuration = get_configuration()
        configuration.base_dir = "/QGIS/tests/testdata/provider/"
        configuration.extension = [".gpkg"]

        if not os.path.isdir( configuration.base_dir ):
            print(
                f"  WARNING: Testdata dir ('{configuration.base_dir}') NOT present in the docker image!!! Skipping 'test_load_vectors' tests...")
            return

        # Set filters for next session
        filter_list = FilterList()
        filter = AlphanumericFilter('EndsWith', 'geopackage', configuration)
        filter_list.addFilter(filter)

        # Load 1 layer
        loader = LoadVectors(self.plugin.iface, configuration)
        self.assertEqual(self.project.count(), 0)
        loader.filterList = filter_list
        res = loader.loadLayers()
        self.assertEqual(res.result, EnumLoadThemAllResult.SUCCESS)
        self.assertEqual(res.layers_found, 1)
        self.assertEqual(res.layers_loaded, 1)
        self.assertTrue(self.project.count() > 0)

        # Check loaded layer
        layers = self.project.mapLayersByName("geopackage")
        self.assertTrue(bool(layers))
        self.assertTrue(layers[0].isValid())

    def test_grouping_keeps_same_named_directories_separate(self):
        with TemporaryDirectory() as directory:
            base = Path(directory)
            for folder, name in (("Archive/Parcels", "historical"), ("Parcels", "current")):
                path = base / folder
                path.mkdir(parents=True)
                (path / f"{name}.geojson").write_text(
                    '{"type":"FeatureCollection","features":[{"type":"Feature",'
                    '"geometry":{"type":"Point","coordinates":[1,2]},"properties":{}}]}',
                    encoding="utf-8",
                )

            configuration = get_configuration()
            configuration.base_dir = directory
            configuration.extension = [".geojson"]
            configuration.b_groups = True
            result = LoadVectors(self.plugin.iface, configuration).loadLayers()
            self.assertEqual(result.layers_loaded, 2)

            project_root = self.project.layerTreeRoot()
            root = project_root.findGroup(base.name)
            self.addCleanup(project_root.removeChildNode, root)
            current, = self.project.mapLayersByName("current")
            historical, = self.project.mapLayersByName("historical")
            current_group = root.findLayer(current.id()).parent()
            historical_group = root.findLayer(historical.id()).parent()
            self.assertEqual(current_group.name(), "Parcels")
            self.assertEqual(current_group.parent(), root)
            self.assertEqual(historical_group.name(), "Parcels")
            self.assertEqual(historical_group.parent().name(), "Archive")
            self.assertEqual(historical_group.parent().parent(), root)

    def test_base_directory_group_is_created_at_project_root(self):
        project_root = self.project.layerTreeRoot()
        archive = project_root.addGroup("Archive")
        self.addCleanup(project_root.removeChildNode, archive)
        archived_parcels = archive.addGroup("Parcels")

        with TemporaryDirectory() as directory:
            base = Path(directory) / "Parcels"
            base.mkdir()
            tree = QGISLayerTree(str(base))
            if tree.root != archived_parcels:
                self.addCleanup(project_root.removeChildNode, tree.root)

            self.assertEqual(tree.root.parent(), project_root)
            self.assertEqual(QGISLayerTree(str(base)).root, tree.root)

    def tearDown(self):
        print('INFO: Removing all layers after load test...')
        self.project.removeAllMapLayers()

    @classmethod
    def tearDownClass(cls):
        print('INFO: Tear down test_load_vectors')
        cls.plugin.unload()


if __name__ == '__main__':
    nose2.main()
