<p align="center">
  <img src="docs/media/logo/kanir_face_logo_final.png" width="72" alt="Kanır Face Logo" />
</p>

<h1 align="center">Kanır RBX Face Animator &amp; Kanır RBX Face Importer</h1>

<p align="center">
  <strong>Blender Add-on <code>v3.28.0</code></strong> (Blender 4.2+ &amp; 5.x) &nbsp;·&nbsp;
  <strong>Roblox Studio Plugin <code>v5.50</code></strong> &nbsp;·&nbsp;
  <strong>Runtime <code>RBXFacePlayer v4.14</code></strong>
</p>

<p align="center">
  <a href="https://create.roblox.com/store/asset/127568422142359/KanirRBXFaceImporter-beta"><strong>Roblox Creator Store (1-Click Studio Plugin)</strong></a>
  &nbsp;·&nbsp;
  <a href="https://github.com/ZXKANIRXZ/kanir-rbx-face-animator/releases/latest"><strong>Download Blender Add-on (.zip)</strong></a>
  &nbsp;·&nbsp;
  <a href="#visual-guides--tutorials"><strong>Visual Guides (PDF)</strong></a>
</p>

> [!WARNING]
> ### BETA NOTICE — PLEASE READ FIRST
> This project is currently in **Beta**. I've tested it on my own setup with R6 and R15 rigs, **but it hasn't been long-term tested on other PCs, Blender setups, or across every export style yet.**
>
> If you run into any bugs, weird export behavior, or broken workflows, please let me know via **[GitHub Issues](https://github.com/ZXKANIRXZ/kanir-rbx-face-animator/issues)**, on the **DevForum thread**, or on **Discord** — I'll fix and push updates as quickly as I can.

<p align="center">
  <img src="docs/media/showcase.webp" width="100%" alt="Kanır RBX Face Animator — Blender to Roblox Studio &amp; All 5 Animators Showcase" />
</p>

---

<p align="center">
  <img src="docs/media/banners/what_is_this_plugin_for.webp" width="100%" alt="What is this plugin for?" />
</p>

I originally made this add-on just to add 2D Roblox face animations to my own Blender animations and short films. As I kept working on it, it grew way past what I originally planned, so I decided to put it on GitHub and build a Roblox Studio plugin to go with it.

Basically, it lets you animate 2D faces, eyes, moving pupils, mouths, and multi-layer FX on **R6 and R15** rigs (including **IK/FK** community rigs) directly inside Blender, pull **Body + Face together in 1 click** over a live localhost bridge, and inject straight into **all 5 major Roblox Studio animation plugins** — **Eclipse Animator, Apex Animator, Phase Animator Lite, STYL Animator, and Moon Animator 2** — or bake self-contained **in-game Cutscene Packs** without manually rigging faces or keyframing decals one by one.

---

## All 5 Studio Animation Plugins &amp; In-Game Export Support

<p align="center">
  <img src="docs/media/all_animators_support.jpg" width="68%" alt="Kanır RBX Face Importer — Supports Eclipse, Apex, Phase, STYL, and Moon Animator 2" />
</p>

Every animator below supports **1-click Body + Face injection** (R6, R15, and IK/FK rigs) with automatic **Smart FPS detection** (`24 / 30 / 60 FPS` non-destructive Blender Re-Pull):

| Studio Animator | Body + Face Injection | Native In-Game Face Export? | Recommended In-Game Workflow |
|---|:---:|:---:|---|
| **☀ Eclipse Animator** | ✅ Full *(R6 &amp; R15)* | ✅ **Yes** (`EclipseCutscenes` + `EclipseCutsceneRuntime`) | Edit in Eclipse &amp; export directly with Eclipse's built-in cutscene exporter, or use our Cutscene Pack. |
| **⚡ Apex Animator** | ✅ Full *(R6 &amp; R15 · lossless optimized)* | ✅ **Yes** (`ApexEngine` + `ApexAnimations` + `CurveAnimation`) | Edit in Apex &amp; export directly via Apex, or use our Cutscene Pack. |
| **★ STYL Animator** | ✅ Full *(R6 &amp; R15 · lossless optimized)* | ✅ **Yes** (`ReplicatedStorage["Styl Animations"]`) | Edit in STYL &amp; export directly via STYL, or use our Cutscene Pack. |
| **◈ Phase Animator Lite** *(tested on Lite only)* | ✅ Full *(R6 &amp; R15 · 180 KB chunked)* | ⚠️ **Motor6D `KeyframeSequence` only** *(Phase Lite native export does not export decals)* | Edit freely in Phase Lite, then click our built-in **`🎬 Bake Cutscene Pack from Phase Save (In-Game)`** button! |
| **☾ Moon Animator 2** | ✅ Full *(R6 &amp; R15)* | ⚠️ **Motor6D `KeyframeSequence` only** *(Moon `Export Rigs` does not export decals)* | Edit freely in Moon, then click our built-in **`🎬 Bake Cutscene Pack from Moon Save (In-Game)`** button! |

> [!TIP]
> **Why the Save → Cutscene Pack buttons for Moon &amp; Phase?**  
> Because Moon Animator 2's native `Export Rigs` and Phase Animator Lite's native `KeyframeSequence` export only save joint transforms and skip `Decal` properties in-game. Our built-in **Bake Cutscene Pack from Moon/Phase Save** buttons read your edited Moon or Phase Lite save directly and generate a ready-to-play `ReplicatedStorage.RBXCutscenes.<Name>` folder (`BodyAnim` + `FaceData` + `FaceAssets` + `Play`) in 1 click!

---

## Side-by-Side Preview (Blender ↔ Roblox Studio 1:1)

Left: **Blender Viewport** · Right: **Roblox Studio** *(real-time playback, zero manual tweaks after export)*

### Full Face Mode (`FULL`)
<p align="center">
  <img src="docs/media/compare/compare_full_face.webp" width="100%" alt="Blender vs Roblox Studio 1:1 Comparison — Full Face Mode" />
  <br />
  <sub><a href="docs/media/compare/compare_full_face.mp4">Download HD MP4 (1440×720 · 30fps)</a></sub>
</p>

### Split Mode — Eyes &amp; Mouth (`SPLIT`)
<p align="center">
  <img src="docs/media/compare/compare_split_eyes_mouth.webp" width="100%" alt="Blender vs Roblox Studio 1:1 Comparison — Split Eyes and Mouth Mode" />
  <br />
  <sub><a href="docs/media/compare/compare_split_eyes_mouth.mp4">Download HD MP4 (1440×720 · 30fps)</a></sub>
</p>

### Pupil Eye Mode (`PUPIL_EYE`)
<p align="center">
  <img src="docs/media/compare/compare_pupil_eye.webp" width="100%" alt="Blender vs Roblox Studio 1:1 Comparison — Pupil Eye Mode" />
  <br />
  <sub><a href="docs/media/compare/compare_pupil_eye.mp4">Download HD MP4 (1440×720 · 30fps)</a></sub>
</p>

### R6 IK/FK Rig — All Modes &amp; Transforms (`Aeresei R6 V2.5`)
<p align="center">
  <img src="docs/media/compare/compare_r6_ik_fk.webp" width="100%" alt="Blender vs Roblox Studio 1:1 Comparison — R6 IK/FK Rig All Modes" />
  <br />
  <sub><a href="docs/media/compare/compare_r6_ik_fk.mp4">Download HD MP4 (1440×720 · 30fps)</a></sub>
</p>

### R15 IK/FK Rig — All Modes &amp; Transforms (`MrXen0 R15 v1.2`)
<p align="center">
  <img src="docs/media/compare/compare_r15_ik_fk.webp" width="100%" alt="Blender vs Roblox Studio 1:1 Comparison — R15 IK/FK Rig All Modes" />
  <br />
  <sub><a href="docs/media/compare/compare_r15_ik_fk.mp4">Download HD MP4 (1440×720 · 30fps)</a></sub>
</p>

---

<p align="center">
  <img src="docs/media/banners/features.webp" width="100%" alt="Features" />
</p>

### Blender Add-on (`v3.28.0` · `kanir_rbx_face_animator`)
- **Universal R6, R15 &amp; IK/FK Rigging (`rig_resolver.py`):** Non-destructive setup that never touches your body Armature keyframes. Auto-detects `FRONT` orientation, dual-armature &amp; IK/FK community rigs (**Aeresei R6 V2.5**, **MrXen0 R15 v1.2**, **RBXMonkey**, and standard Roblox rigs), hides baked head faces automatically, keeps pose-invariant scale during flips/headstands, and includes a manual **Custom Rig Override** picker.
- **Kanır Live Studio Bridge (`live_bridge.py`):** One-click localhost HTTP bridge (main-thread safe via `bpy.app.timers`) so Roblox Studio can pull **Face Only** or **Body + Face together** (via installed **RBXMonkey**) with zero manual copy-paste!
- **Non-Destructive Smart FPS Resampling (`24 / 30 / 60 FPS`):** When Studio requests a different FPS to match a target animator save, Blender evaluates F-Curve subframes (`frame_set(int, subframe)`) and thins dense body keys non-destructively — preserving exact duration without ever modifying your Blender scene FPS or keyframes.
- **Non-Freezing 1-Pass JSON Baking + Progress Bar:** Evaluates all active face bones in a single pass (~10× faster on multi-channel / Multi-FX rigs) with a smooth modal progress bar (`ESC` to cancel) right beneath **Copy for Studio**.
- **Graph Editor Curve &amp; Constraint-Accurate Export:** Automatically bakes non-linear Graph Editor curves (**Bezier / Ease, Bounce, Elastic, Back, Constant/Stepped**, and active **F-Curve modifiers** like Noise) with smart error-bounded thinning and post-constraint limit clamping so Blender and Studio match 1:1.
- **3D Look-At Target:** Constraint-based `RBX_LookTarget` sphere so eyes &amp; pupils naturally track any 3D point or camera, with `CONSTANT` auto-keyed Influence + quick **`0` / `1`** toggle buttons, `CONSTANT` Lock/Unlock Camera, and 1:1 export to Studio.
- **Smart Auto-Key, Auto-Blink &amp; Idle Face Loop:** Auto-Key starts ON with `LocRotScale` keying protection, automatically anchors `CONSTANT` expression slots on mode/Dual-Eye switches, and auto-switches `Solid`/`Wireframe` viewports to `Material Preview`. Also generates natural Auto-Blinks (with Pupil Hide) and custom-order Idle Loops.
- **Settings Tab, Stress-Test Generator &amp; Debug Logger:** Dedicated Settings tab with **TR/EN** language switcher, 1-click **Auto Full Test Animation** (7-stage coverage: Full, Split, Micro-Blinks, Blank Gap, Dual Eyes, Pupil, Multi-FX, 360° orbit &amp; hard cuts), and **Copy Debug Log**.
- **Expression Presets &amp; Nested Folder Catalog Gallery:** Shareable preset codes, unlimited nested subfolders (`faces/`, `eyes/`, `mouths/`, `extras/`, `pack/`), persistent tree state + **`Remember Last`**, Pick-Up &amp; Drop moving (`GRIP`), and Multi-Character Isolation.

![Blender Face Rig Preview](docs/images/blender_face_rig.png)

### Roblox Studio Plugin (`v5.50` · `KanirRBXFaceStudio.rbxmx` · `RBXFacePlayer v4.14`)
- **1:1 Blender ↔ Studio Parity (R6, R15 &amp; IK/FK):** Supports both classic `SpecialMesh` heads and modern R15 `MeshPart` heads with calibrated scale, orbit radius, depth ordering, unique `RBX*FaceDecal` layer naming, clean Dual-Eyes / Pupil / Multi-FX isolation, and automatic **IK/FK control-bone filtering** (drops non-Roblox Blender helper bones like `*-IK`, `*-Pole`, `MasterControl` so saves stay lean and clean).
- **Kanır Live Studio Bridge (1-Click Body + Face Pull):** Pull **Face Only** or **Body + Face together** directly from Blender (`🔥 Pull Body + Face (RBXMonkey)`) without auto-playing or wiping your workflow. Shows a live cyan **`⚡ Pulled`** badge + **`✓ JSON: XX.XXs · XX FPS · XXXF · X FX`** indicator; pressing **`▶ Face Preview`** automatically runs synchronized Body + Face preview, and **`X Clear`** restores your previous JSON cleanly.
- **Smart Save FPS Detection &amp; Mismatch Guard Modal:** Displays live **`[XX FPS]`** tags on every animator save row. If your pulled animation FPS differs from the target save's FPS (e.g. `30 FPS` vs `60 FPS` or `24 FPS`), a modal pops up letting you either **⚡ Re-Pull at Target FPS &amp; Auto-Inject** (non-destructively from Blender) or **▶ Inject As-Is**.
- **All 5 Studio Animators — Native Body + Face Injection (All `xpcall`-Protected):**
  - **☀ Eclipse Animator:** Injects R6 &amp; R15 Body + Face Motor6D motion, 2D Scale, and `EclipseProperties` (`Texture`, `Transparency`, `OrigFace_Hide`) directly into `Eclipse Animator Saves`.
  - **⚡ Apex Animator:** Injects Zstd + Base64 JSON (`__ApexAnimatorSaves`) with **lossless curve simplification** (up to ~50–60% smaller saves &amp; curves), continuous 360° Euler unwrap, 2D Scale, Body + Face, and `Head.face` hiding.
  - **◈ Phase Animator Lite (`PhaseCompactV2` · tested on Lite only):** Full Body + Face injection into `ServerStorage.PhaseAnimatorSaves` with delta-frame timestamps, safe Body hold deduplication, slot-10 `Motor6D.C1`, 180 KB `DataChunks`, DJB2 `ContentHash`, `PhaseRefLedger` attributes, plus **🎬 Bake Cutscene Pack from Phase Save (In-Game)**.
  - **★ STYL Animator:** Full Body + Face injection into `ServerStorage.StylAnimator["Rig Animations"]` (`Data_1..N` 180 KB chunks + `Scene` manifest) with **lossless collinear keyframe optimization** (~40–60% lighter tracks) and automatic `Live` collab cleanup.
  - **☾ Moon Animator 2:** Full Body + Face injection into `ServerStorage.MoonAnimator2Saves` (`Rig/_joint` with `_hier`, `Decal.Texture/Transparency`, `BasePart.Size`, R6 &amp; R15), plus **🎬 Bake Cutscene Pack from Moon Save (In-Game)**.
- **Live Preview, GPU Texture Preloader &amp; Saved Pack JSON Preview:** Sticky GPU texture warmer (`1x1` live `ImageLabel` + `PreloadAsync`), frame-by-frame stepping (`-1F` / `+1F`), and automatic JSON panel preview + auto-restore when previewing Saved Cutscene Packs.
- **Unified Cutscene Packs (`ReplicatedStorage.RBXCutscenes`):** Bundles Body `KeyframeSequence`, Blender `FaceData`, preloaded `FaceAssets`, and a ready-to-use `Play` module into a single folder — works immediately in Studio Playtest (`F5`) even before publishing the body animation.
- **Built-in Facepack PNG Exporter (Tab 2):** Exports Studio Decal facepacks to transparent `Name_AssetID.png` files via a local bridge (Creator Store HTTP compatible), with an optional **Keep Subfolders** toggle.

![Eclipse Animator Face Timeline](docs/images/eclipse_face_animation.jpg)

---

<p align="center">
  <img src="docs/media/banners/animation_styles.webp" width="100%" alt="Animation Styles & Modes" />
</p>

You can choose the exact style your project needs — or mix them together in the same animation:

| Mode | What It Does | Best For |
|---|---|---|
| **Full Face (`FULL`)** | Single full-face texture layer (`Face_Ctrl`) with swap, slide, rotate, and squash & stretch. | Classic Roblox faces, quick swaps. |
| **Split (`SPLIT`)** | Separate **Eyes** (`Eye_Ctrl`) and **Mouth** (`Mouth_Ctrl`) layers. Supports **Dual Eyes** (`LeftEye_Ctrl` / `RightEye_Ctrl`) for asymmetric expressions. | Talking, lip-sync, expressive cartoon/anime styles. |
| **Pupil Eye (`PUPIL_EYE`)** | Eye whites + independent moving pupils (`Pupil_Ctrl`, `LeftPupil_Ctrl`, `RightPupil_Ctrl`) clipped to eye bounds, with 3D Look-At support. | Expressive eye tracking, short films, stylised characters. |
| **Hybrid (`HYBRID` — Recommended)** | Combines **all three** (`Full = 0`, `Split = 1`, `Pupil Eye = 2`) in one rig and lets you switch mid-animation with a single keyframe. | Cutscenes & films that mix classic faces with animated pupils. |
| **Extras / FX (`1–8` Layers)** | Up to 8 extra overlay layers (`RBXExtraPart`..`RBXExtraPart_8`) for blush, sweatdrops, anger marks, or glasses. | Anime/cartoon reaction effects. |

**Roblox Studio Rig Setup Modes:**
- **`⚙ Motor6D` (Recommended):** Uses ultra-thin curved-orbit `Motor6D` layers on `Head` so faces can slide, rotate, scale, track 3D Look-At targets, and work with Cutscene Packs & Eclipse Animator.
- **`✨ Clean Decal`:** Places layered `Decal`s directly on `Head` with zero extra parts — ideal if you only want lightweight static expression swaps.

---

<p align="center">
  <img src="docs/media/banners/in_game_scripts_api.webp" width="100%" alt="In-Game Scripts & API" />
</p>

You don't need to build any animation system from scratch. When you click **Create Cutscene Pack** in Studio, the plugin creates everything for you in `ReplicatedStorage`:

```text
ReplicatedStorage/
├── RBXFacePlayer                  # Shared runtime engine (require this once)
└── RBXCutscenes/
    └── MyCutscene/                # Your self-contained Cutscene Pack
        ├── Play                   # Ready-to-use controller (Cutscene.Start / Cutscene.Info)
        ├── FaceData               # Exported Blender face keyframes (auto-chunked if large)
        ├── FaceAssets             # Preloaded Decal cache (zero flicker on swap)
        ├── BodyAnim               # Optional body KeyframeSequence (works in F5 immediately)
        └── BodyAnimId             # StringValue: paste published rbxassetid:// here for live games
```

### 1. Play a Cutscene in 1 Line (and Chain Cutscenes)
```lua
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local FP = require(ReplicatedStorage:WaitForChild("RBXFacePlayer"))

-- Play a saved pack by name and wait until it finishes:
FP.PlayPack(characterRig, "IntroScene", false):Wait()
FP.PlayPack(characterRig, "BossLaugh", false):Wait()
```

### 2. Full Control Over a Running Cutscene (`CutsceneHandle`)
```lua
local Cutscene = require(ReplicatedStorage.RBXCutscenes.IntroScene.Play)

print(Cutscene.Info.Name, Cutscene.Info.Duration, Cutscene.Info.Mode)

local handle = Cutscene.Start(characterRig, false) -- (rig, looped)
handle.Completed:Once(function()
	print("Cutscene finished!")
end)

-- Available controls on every handle:
handle:Pause()
handle:Resume()
handle:IsPlaying() -- boolean
handle:Wait()      -- yields until finished
handle:Stop()      -- stops early and automatically restores Idle / Static / Original face
```

### 3. Dynamic Gameplay Faces (Idle Blink, Reactions & Health)
```lua
local FP = require(ReplicatedStorage:WaitForChild("RBXFacePlayer"))

-- 1) Automatic blinking Idle (automatically pauses during cutscenes and resumes when done!):
local idle = FP.StartIdle(characterRig, {
	eye = 105279623384749,
	mouth = 11512365727,
	blinkEye = 11526531519,
	blinkIntervalMin = 2.5,
	blinkIntervalMax = 5.5,
})
-- Tip: You can also pass a FaceData module directly: FP.StartIdle(characterRig, faceData)

-- 2) Set a static expression (optional offsets: { x, y, sx, sy, rot }):
FP.SetStaticExpression(characterRig, { eye = 105279623384749, mouth = 11512365727 })

-- 3) Play a temporary 1-second reaction (auto-returns to Idle -> last Static -> Original face):
FP.TriggerReaction(characterRig, { mouth = 11512440500 }, 1.0)

-- 4) Auto-react whenever the character takes damage:
FP.BindHealthReaction(characterRig, { mouth = 11512310200 }, 0.6)

-- 5) Reset back to the character's original Roblox face:
FP.ResetFace(characterRig)
```

### 4. Multiplayer Tip & Publishing Live Games
- **Multiplayer (`Server → Clients`):** Fire a `RemoteEvent:FireAllClients(characterRig, "IntroScene", false)` from the Server and call `FP.PlayPack(...)` inside a `LocalScript`. Running face updates on each client gives smooth 60 FPS playback with zero server replication lag.
- **Published Games:** `BodyAnim` works automatically in Studio Playtest (`F5`). Before publishing your game, right-click `BodyAnim` inside the pack → **Save to Roblox** → paste the `rbxassetid://...` into `BodyAnimId`. *(If forgotten in a live game, `Play.Start` prints a helpful warning in Output.)*

---

<p align="center">
  <img src="docs/media/banners/quick_start.webp" width="100%" alt="Quick Start" />
</p>

### 1. Download & Install ([GitHub Releases](https://github.com/ZXKANIRXZ/kanir-rbx-face-animator/releases/latest) · [Roblox Creator Store](https://create.roblox.com/store/asset/127568422142359/KanirRBXFaceImporter-beta))
- **Blender (`4.2+` / `5.x`):** Download the latest `kanir_rbx_face_animator_*.zip` from [GitHub Releases](https://github.com/ZXKANIRXZ/kanir-rbx-face-animator/releases/latest) → in Blender open **Edit → Preferences → Get Extensions → ▾ (top right) → Install from Disk...** *(bundled community face packs are included inside `pack/`!)*.
- **Roblox Studio (1-Click — Recommended):** Install directly from the **[Roblox Creator Store](https://create.roblox.com/store/asset/127568422142359/KanirRBXFaceImporter-beta)** *(or manually download `KanirRBXFaceStudio.rbxmx` into `%LOCALAPPDATA%\Roblox\Plugins\` and reopen Studio)*.

### 2. Animate &amp; Export
1. **Blender:** Select your R6 or R15 Rig → open **Kanır Face** (`N` panel) → choose **Hybrid** (or Full / Split / Pupil Eye) → animate expressions &amp; control bones → enable **Start Live Bridge** in the Export tab *(or click **Copy for Studio** for manual JSON paste)*.
2. **Roblox Studio (`Kanır Face Importer`):**
   - **Card 1:** Select your Rig → choose **`⚙ Motor6D`** (or `✨ Clean Decal`) → **Setup Face System on Rig**.
   - **Card 2:** Click **`🔥 Pull Body + Face (RBXMonkey)`** *(or `⚡ Pull Face` / paste JSON with `Ctrl+V`)* → click **▶ Face Preview** to watch Body + Face synced live. *(Note: On your first Live Bridge pull, Roblox Studio will ask once to allow local HTTP requests — everything stays 100% local on your PC.)*
   - **Card 3:** Create a **🎬 Cutscene Pack** for in-game use — or inject Body + Face directly into **Eclipse**, **Apex**, **Phase**, **STYL**, or **Moon Animator 2** (with automatic Smart FPS mismatch detection &amp; 1-click Re-Pull!).

---

## Visual Guides &amp; Tutorials

### 1. Visual Button Guide (9 Slides)
Every tab, mode picker, and button in both the **Blender Add-on** and the **Roblox Studio Plugin**, explained on 9 annotated slides.

> **[Open Full-Size Web Guide (`docs/GUIDE.md`)](docs/GUIDE.md)** &nbsp;·&nbsp; **[View / Download PDF (9 Slides · 1.6 MB)](docs/Kanir_RBX_Face_Visual_Guide.pdf)**

### 2. Facepack PNG Exporter Guide — Studio → Blender Bridge (5 Slides)
Step-by-step walkthrough for exporting any Roblox Toolbox Decal Facepack into transparent `Name_AssetID.png` files inside Blender's Face Gallery.

> **[Open Step-by-Step Web Guide (`docs/PNG_EXPORT_GUIDE.md`)](docs/PNG_EXPORT_GUIDE.md)** &nbsp;·&nbsp; **[View / Download PDF (5 Slides · 1.0 MB)](docs/Kanir_PNG_Exporter_Guide.pdf)**

### 3. Eclipse Animator Integration Guide — Face + Body Timeline (8 Slides)
Step-by-step workflow for injecting Blender `Motor6D` face transforms &amp; `FACEDECAL` texture swaps into **Eclipse Animator**, matching Timeline FPS, and importing `rbxmonkey` body animations.

> **[Open Step-by-Step Web Guide (`docs/ECLIPSE_GUIDE.md`)](docs/ECLIPSE_GUIDE.md)** &nbsp;·&nbsp; **[View / Download PDF (8 Slides · 1.7 MB)](docs/Kanir_Eclipse_Animator_Guide.pdf)**

Click any slide below to view it full-size:

<table>
  <tr>
    <td align="center" width="33%">
      <a href="docs/GUIDE.md#01-blender-rig--setup"><img src="docs/media/guide/slide_01_blender_rig_setup.png" alt="Slide 01 — Blender Rig & Setup" /></a><br />
      <sub><strong>01.</strong> <a href="docs/GUIDE.md#01-blender-rig--setup">Blender: Rig &amp; Setup</a></sub>
    </td>
    <td align="center" width="33%">
      <a href="docs/GUIDE.md#02-face-pickers-by-mode"><img src="docs/media/guide/slide_02_blender_modes.png" alt="Slide 02 — Face Pickers by Mode" /></a><br />
      <sub><strong>02.</strong> <a href="docs/GUIDE.md#02-face-pickers-by-mode">Face Pickers by Mode</a></sub>
    </td>
    <td align="center" width="33%">
      <a href="docs/GUIDE.md#03-face-gallery-popup"><img src="docs/media/guide/slide_03_blender_gallery.png" alt="Slide 03 — Face Gallery Popup" /></a><br />
      <sub><strong>03.</strong> <a href="docs/GUIDE.md#03-face-gallery-popup">Face Gallery Popup</a></sub>
    </td>
  </tr>
  <tr>
    <td align="center">
      <a href="docs/GUIDE.md#04-control-rig-presets-bounds--3d-look-at"><img src="docs/media/guide/slide_04_blender_rig_lookat.png" alt="Slide 04 — Control Rig & 3D Look-At" /></a><br />
      <sub><strong>04.</strong> <a href="docs/GUIDE.md#04-control-rig-presets-bounds--3d-look-at">Control Rig &amp; 3D Look-At</a></sub>
    </td>
    <td align="center">
      <a href="docs/GUIDE.md#05-auto-blink--idle-face-loop"><img src="docs/media/guide/slide_05_blender_blink_idle.png" alt="Slide 05 — Auto-Blink & Idle Loop" /></a><br />
      <sub><strong>05.</strong> <a href="docs/GUIDE.md#05-auto-blink--idle-face-loop">Auto-Blink &amp; Idle Loop</a></sub>
    </td>
    <td align="center">
      <a href="docs/GUIDE.md#06-blender-export--png-bridge"><img src="docs/media/guide/slide_06_blender_export.png" alt="Slide 06 — Blender Export & PNG Bridge" /></a><br />
      <sub><strong>06.</strong> <a href="docs/GUIDE.md#06-blender-export--png-bridge">Blender: Export &amp; PNG Bridge</a></sub>
    </td>
  </tr>
  <tr>
    <td align="center">
      <a href="docs/GUIDE.md#07-roblox-studio-rig-setup--face-preview"><img src="docs/media/guide/slide_07_studio_setup_preview.png" alt="Slide 07 — Studio Setup & Preview" /></a><br />
      <sub><strong>07.</strong> <a href="docs/GUIDE.md#07-roblox-studio-rig-setup--face-preview">Studio: Setup &amp; Preview</a></sub>
    </td>
    <td align="center">
      <a href="docs/GUIDE.md#08-roblox-studio-cutscene-packs--eclipse"><img src="docs/media/guide/slide_08_studio_cutscene_eclipse.png" alt="Slide 08 — Studio Cutscene Packs & Eclipse" /></a><br />
      <sub><strong>08.</strong> <a href="docs/GUIDE.md#08-roblox-studio-cutscene-packs--eclipse">Studio: Cutscenes &amp; Eclipse</a></sub>
    </td>
    <td align="center">
      <a href="docs/GUIDE.md#09-roblox-studio-png-exporter"><img src="docs/media/guide/slide_09_studio_png_export.png" alt="Slide 09 — Studio PNG Exporter" /></a><br />
      <sub><strong>09.</strong> <a href="docs/GUIDE.md#09-roblox-studio-png-exporter">Studio: PNG Exporter (Tab 2)</a></sub>
    </td>
  </tr>
</table>

<details>
<summary><strong>Or expand all 9 slides full-width here</strong></summary>

1. **Blender Tab 1 — Rig & Setup**  
   ![Rig & Setup](docs/media/guide/slide_01_blender_rig_setup.png)
2. **Face Pickers by Mode (`Full` · `Split` · `Pupil Eye`)**  
   ![Modes](docs/media/guide/slide_02_blender_modes.png)
3. **Face Gallery Popup (Folder Tree & PNG Picker)**  
   ![Face Gallery](docs/media/guide/slide_03_blender_gallery.png)
4. **Control Rig, Presets, Bounds & 3D Look-At**  
   ![Control Rig & Look-At](docs/media/guide/slide_04_blender_rig_lookat.png)
5. **Auto-Blink & Idle Face Loop**  
   ![Auto-Blink & Idle Loop](docs/media/guide/slide_05_blender_blink_idle.png)
6. **Blender Export & PNG Bridge**  
   ![Export](docs/media/guide/slide_06_blender_export.png)
7. **Roblox Studio — Rig Setup & Face Preview (Cards 1 & 2)**  
   ![Studio Setup & Preview](docs/media/guide/slide_07_studio_setup_preview.png)
8. **Roblox Studio — Cutscene Packs & Eclipse (Card 3)**  
   ![Studio Cutscene & Eclipse](docs/media/guide/slide_08_studio_cutscene_eclipse.png)
9. **Roblox Studio — Facepack PNG Exporter (Tab 2)**  
   ![Studio PNG Export](docs/media/guide/slide_09_studio_png_export.png)

</details>

---

<p align="center">
  <img src="docs/media/banners/community_ecosystem.webp" width="100%" alt="Community Ecosystem" />
</p>

Tools, rigs, and face packs built by the Roblox community that work alongside **Kanır RBX Face Animator &amp; Importer**:

### Compatible Studio Animators &amp; Bridges (Credits)
All credit for these animation plugins and bridges belongs to their respective creators — **Kanır RBX Face Importer** integrates with their save formats and workflows so animators can use whichever tool they prefer:

- **[Eclipse Animator](https://create.roblox.com/store/asset/86116556258301/Eclipse-Animator)** *(by **@riftkuro**)* — **Full Body + Face Injection &amp; Native Cutscene Export:** Injects R6 &amp; R15 Body + Face `Motor6D` transforms, 2D Scale, and `EclipseProperties` (`Texture`, `Transparency`, `OrigFace_Hide`) straight into Eclipse saves.
- **[Apex Animator](https://apexanimator.com)** *(by **@codedtocode** · Roblox Creator Store &amp; DevForum)* — **Full Body + Face Injection &amp; Native `ApexEngine` Export:** Injects lossless-optimized Zstd/Base64 curves, 2D Scale, and `Head.face` hiding directly into `__ApexAnimatorSaves`.
- **[Phase Animator Lite](https://phaseplugins.com)** *([Creator Store](https://create.roblox.com/store/asset/130301148315515/Phase-Animator) · by **@aaronalmendarew10998** / Phase Plugins — tested with **Phase Animator Lite** only)* — **Full Body + Face Injection (`PhaseCompactV2`) + Built-in Save → Cutscene Pack:** Injects chunked `DataChunks` + `PhaseRefLedger` saves directly into `PhaseAnimatorSaves`, and converts edited Phase Lite saves into playable in-game `RBXCutscenes` packs.
- **[STYL Animator](https://stylanimator.netlify.app)** *(STYL:Animator — Roblox Studio animation &amp; VFX suite)* — **Full Body + Face Injection &amp; Native `Styl Animations` Export:** Injects lossless-optimized `Data_1..N` chunks and `Scene` manifests directly into `ServerStorage.StylAnimator["Rig Animations"]`.
- **[Moon Animator 2](https://create.roblox.com/store/asset/4725618216/Moon-Animator-2)** *(by **@xsixx**)* — **Full Body + Face Injection + Built-in Save → Cutscene Pack:** Injects `Rig/_joint` + `Decal` + `Size` tracks directly into `ServerStorage.MoonAnimator2Saves`, and converts edited Moon saves into playable in-game `RBXCutscenes` packs.
- **[RBXMonkey — Blender Animations](https://create.roblox.com/store/asset/16708835782/RBXMonkey-Blender-Animations)** *(by **Cautioned** · [GitHub](https://github.com/Cautioned/Blender-Animations-Plugin) · [Original DevForum Thread by Den_S](https://devforum.roblox.com/t/blender-rig-exporter-animation-importer/34729))* — **Live Body Rig &amp; Animation Bridge:** Export R6/R15/IK-FK rigs to Blender and power our 1-click **`🔥 Pull Body + Face (RBXMonkey)`** live sync straight into Studio (requires RBXMonkey installed in Blender).

### Tested IK/FK Blender Rigs *(download separately from their creators)*
- **[Aeresei R6 IK + FK Blender Rig (V2.5)](https://devforum.roblox.com/t/r6-ik-fk-blender-rig-v222/3586405)** *(by **Aeresei** · MIT)* — Auto-detected dual-armature support (`Head_MBlocky` + `InternalArmature`), hides the baked head face without affecting torso/limb materials, and keeps `RigUtilities.py` working.
- **[MrXen0 R15 Rig for Blender 4.0+ (v1.2)](https://mrxen0.gumroad.com/l/xrdqsb)** *(by **MrXen0**)* — Auto-detected R15 rig binding, pose-invariant face scale during flips/headstands, and automatic baked face hiding.
- **Standard Roblox &amp; `rbxmonkey` R6 / R15 Rigs** — Supported out-of-the-box with automatic `FRONT` detection, plus a manual **Custom Rig Override** picker for any custom rig hierarchy.

### Included Community Face Packs &amp; Credits
The release `.zip` comes with three popular community face packs pre-organized inside `pack/` so you can start testing right away:

- **AltiWyre's Face Pack** (eyes, mouths, speech phonemes, pupils, full faces &amp; FX) — created by **[@AltiWyre](https://www.roblox.com/users/51636134/profile)** *(Roblox Creator Marketplace / Toolbox)*.
- **Playtime Face Pack** (simple, silly/cute, alternates &amp; misc expressions) — created by **[@playtimeyaa](https://www.roblox.com/users/667560314/profile)** *(Roblox Creator Marketplace / Toolbox)*.
- **Zill's Eye Pack V3** (pupil eye backgrounds &amp; separate pupils) — created by **Zill** *(Roblox Creator Marketplace / Toolbox)*.

*(Note: All credit for these face assets and rigs belongs to their original creators. Rigs are linked only and never bundled. If you are the creator of any bundled face pack and prefer it not to be included out-of-the-box, please reach out and I will remove it immediately.)*

- **Inspiration Credit:** Clean head decal workflow inspired by [mr-xen0/rbx-faceanim-exporter](https://github.com/mr-xen0/rbx-faceanim-exporter).

---

## License

This project uses a clean dual-license structure (see [LICENSE](LICENSE)):
- **Blender Add-on (`blender_addon/`):** Licensed under **GNU GPL v3.0 or later (`GPL-3.0-or-later`)**, as required for Blender Python add-ons.
- **Roblox Studio Plugin & `RBXFacePlayer` Runtime (`roblox_studio_plugin/`):** Licensed under the **MIT License** — free to use, modify, and ship in any personal or commercial Roblox experience.
