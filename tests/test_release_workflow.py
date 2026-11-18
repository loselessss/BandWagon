import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "release.yml"


class ReleaseWorkflowStructureTests(unittest.TestCase):
    def test_release_metadata_and_notes_are_consistent(self):
        from bandwagon.meta import APP_VERSION, RELEASE_DATE
        installer = (ROOT / 'installer.iss').read_text(encoding='utf-8-sig')
        changelog = (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8')
        self.assertIn(f'#define MyAppVersion "{APP_VERSION}"', installer)
        self.assertTrue(changelog.startswith(f'# BandWagon v{APP_VERSION} 패치노트\n({RELEASE_DATE})'))
        self.assertNotIn('scripts/build_msix.py', self.workflow)
        self.assertIn('Release regression tests failed.', self.workflow)

    @classmethod
    def setUpClass(cls):
        cls.workflow = WORKFLOW.read_text(encoding="utf-8")
        cls.process = (ROOT / "RELEASE_PROCESS.md").read_text(encoding="utf-8")

    def test_source_preparation_is_a_required_dependency(self):
        self.assertIn("prepare-source:", self.workflow)
        self.assertIn("build-windows:\n    name: Build Windows installers\n    needs: prepare-source", self.workflow)
        self.assertIn("- prepare-source\n      - build-windows", self.workflow)

    def test_source_assets_are_prepared_before_binary_assets(self):
        source_pos = self.workflow.index("git archive")
        binary_pos = self.workflow.index("Build the application directory")
        self.assertLess(source_pos, binary_pos)
        self.assertIn("actions/upload-artifact@v4", self.workflow)
        self.assertIn("name: release-source-assets", self.workflow)
        self.assertIn('source-extra/BandWagon-${VERSION}/DEPENDENCIES_BUILD.md', self.workflow)
        self.assertIn('unzip -tq "$source_zip"', self.workflow)

    def test_stable_release_has_required_asset_names(self):
        required_patterns = (
            r'BandWagon_Setup_\$\{VERSION\}\.exe',
            r"BandWagon_Setup_latest\.exe",
            r'BandWagon_Portable_\$\{VERSION\}\.zip',
            r"BandWagon_Portable_latest\.zip",
            r'BandWagon_Source_\$\{VERSION\}\.zip',
        )
        for pattern in required_patterns:
            self.assertRegex(self.workflow, pattern)
        self.assertNotIn('BandWagon_Source_${VERSION}.zip.sha256', self.workflow)
        self.assertNotIn('BandWagon_Dependencies_Build_${VERSION}.md', self.workflow)
        self.assertIn('body_path: release-body.md', self.workflow)
        self.assertNotIn('## Downloads', self.workflow)

    def test_no_source_prerelease_or_source_tag_is_created(self):
        self.assertNotRegex(self.workflow, r"(?i)source[-_]?(?:pre)?release")
        self.assertNotRegex(self.workflow, r"v(?:\$\{\{[^}]+\}\}|\$\{VERSION\})-source")
        self.assertIn("prerelease: false", self.workflow)
        self.assertIn("별도의 `-source` 태그", self.process)

    def test_process_document_points_to_normal_release_page(self):
        self.assertIn("releases/tag/vX.Y.Z", self.process)
        self.assertIn("vX.Y.Z-source", self.process)
        self.assertIn("v2.3.0 및 그 이전 릴리스", self.process)

    def test_msix_is_local_only_and_never_uploaded_by_actions(self):
        self.assertFalse((ROOT / '.github/workflows/msix.yml').exists())
        self.assertNotIn('path: Output/\n', self.workflow)
        self.assertIn("compgen -G 'release-assets/*.msix'", self.workflow)
        self.assertIn('MSIX packages are local-only', self.workflow)
        for workflow in (ROOT / '.github/workflows').glob('*.yml'):
            text = workflow.read_text(encoding='utf-8')
            self.assertNotIn('path: Output/*.msix', text)
            self.assertNotIn('name: BandWagon-MSIX', text)


if __name__ == "__main__":
    unittest.main()
