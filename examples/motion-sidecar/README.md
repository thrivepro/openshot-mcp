# Example motion-graphics sidecar for `motion_render`

The MCP never runs arbitrary commands: set `OPENSHOT_MCP_MOTION_DIR` to this directory and
`motion_render` will only execute argv templates listed in [`templates.json`](templates.json),
with `{output}` and `{props_file}` substituted.

```jsonc
// agent host config (e.g. opencode.jsonc)
"environment": { "OPENSHOT_MCP_MOTION_DIR": "/path/to/openshot-mcp/examples/motion-sidecar" }
```

Then from the agent:

```
motion_render(template="lower-third", output_path="/tmp/out/intro.webm",
              params={"text": "Big news", "seconds": 2, "width": 1080, "height": 1920})
motion_overlay_import(path="/tmp/out/intro.webm")   # places it on the top layer
```

- `render_lower_third.py` here is a dependency-light example (Pillow frames → ffmpeg; `.webm`
  output keeps alpha for clean overlays, `.mp4` drops it).
- For full code-first motion graphics (kinetic typography, branded intros, charts), swap in a
  Remotion project: the `intro-remotion` template entry shows the shape —
  `["npx", "remotion", "render", "src/index.tsx", "{output}", "--props={props_file}"]`
  (Remotion's hosted MCP was shut down 2026-10-26; render headless via `npx remotion render` —
  see remotion.dev/docs/agents). Mind Remotion's license terms for commercial use.
  Alternatives: HyperFrames (HTML/CSS), Revideo (MIT), Motion Canvas, Manim.

Requirements for the bundled example: `pip install 'openshot-mcp[composites]'` (Pillow), ffmpeg,
and DejaVu/Liberation fonts (falls back to PIL's default font).
