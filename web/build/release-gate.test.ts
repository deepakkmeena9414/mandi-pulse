import { execFileSync } from 'node:child_process'
import { mkdtemp, realpath, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { build } from 'vite'
import { it } from 'vitest'

it.each(['production', 'national'])('passes the Pages release inventory gate with the real %s build', async (mode) => {
  const outDir = await mkdtemp(join(await realpath(tmpdir()), 'mandi-release-'))
  try {
    await build({ mode, build: { outDir }, logLevel: 'silent' })
    execFileSync('python3', ['-B', '-c', `
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from scripts.ci.releases import REGIONAL_MANIFEST, copy_shell, precache_inventory, read_json, regional_photos, shell_inventory

site = Path(sys.argv[1])
shipped = shell_inventory(site, True)
precache = precache_inventory((site / "sw.js").read_bytes())
assert "apple-touch-icon.png" in precache
assert "regions/manifest.json" in shipped
artwork = {name for name in shipped if name.startswith(("regions/art/", "regions/photo/"))}
assert len(artwork) >= 36
assert not (artwork | {"regions/manifest.json", "optional-assets.json"}) & precache.keys()

manifest = read_json(site / REGIONAL_MANIFEST)
photographed = next((entry for entry in manifest.values() if "photo" in entry), None)
if photographed:
    with TemporaryDirectory() as directory:
        output = Path(directory)
        filtered = copy_shell(site, output, shipped, {shipped[photographed["photo"]]})
        for photo in regional_photos(photographed):
            assert photo not in filtered and not (output / photo).exists()
        assert filtered["sw.js"] != shipped["sw.js"]
        assert precache_inventory((output / "sw.js").read_bytes()) == precache
`, outDir], { cwd: fileURLToPath(new URL('../../', import.meta.url)), stdio: 'pipe' })
  } finally {
    await rm(outDir, { recursive: true, force: true })
  }
}, 35_000)
