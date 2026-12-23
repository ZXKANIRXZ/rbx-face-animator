# Changelog — Kanır RBX Face Animator

Release notes for both the **Blender Add-on** (`blender_addon/rbx_face_animator`) and the **Roblox Studio Plugin** (`roblox_studio_plugin/KanirRBXFaceStudio.rbxmx`).

---

## Roblox Studio Plugin

### v5.50
- **IK/FK Control-Bone Filter on Live Bridge Body Pull (`buildKfsFromRBXMonkey`):**
  - Filters out non-Roblox Blender IK/FK helper bones (e.g. `LeftArm-IK`, `LeftArm-Pole`, `MasterControl`, `*_SOFTIK`, `*_Positioner`) that do not exist as `Motor6D` parts on the target rig — keeping Eclipse & Apex saves up to **3× smaller** and spotless on IK/FK rigs.

### v5.49
- **FPS Mismatch Modal Label Clarity:**
  - Simplified the secondary button from `▶ Inject As-Is (30 -> 60 FPS)` to **`▶ Inject As-Is (30 FPS)`** / **`▶ Olduğu Gibi Enjekte Et (30 FPS)`** so it clearly contrasts with the Re-Pull button.

### v5.48
- **Smart Save FPS Detection, JSON FPS Indicator & Live Bridge Re-Pull Modal:**
  - Added live **FPS indicator** directly in the JSON metadata bar (e.g. `✓ JSON: 32.17s · 30 FPS · 965F · 3 FX`).
  - Added live **`[XX FPS]`** badge to all 5 animator save selector rows (**Eclipse**, **Apex**, **Phase**, **Styl**, **Moon Animator 2**) using fast save FPS peeking (`C.peekSaveFps`).
  - Added **FPS Mismatch Guard Modal (`C.fpsGuard`)**: whenever you click Inject on any of the 5 animators and the loaded animation FPS differs from the target save's FPS (e.g. `30 FPS` vs `60 FPS`), a sleek modal pops up with:
    - **⚡ Re-Pull `<Target> FPS` & Inject (Blender):** Requests non-destructive `target_fps` resampling over Live Bridge (`GET /pull_body_face?target_fps=...` or `/pull_face?target_fps=...`) and automatically injects once received.
    - **▶ Inject As-Is:** Immediately injects using automatic time-based scaling.
    - **X Cancel:** Cancels injection.

### v5.47
- **Phase Save → Cutscene Pack Extractor Fix (`PhaseBakePack`):**
  - Fixed Phase `J` track part name index (`tr[4]` = `Part1` instead of `tr[5]` = `Part0`), restoring full Face Motor6D motion and R6/R15 Body joint extraction.
  - Fixed `PhaseRefLedger` token lookup to match both `"r0001"` and `"phase-ref:r0001"` prefixed property track targets, restoring `Decal.Texture`, `Decal.Transparency`, and `BasePart.Size` extraction into `FaceData` & `FaceAssets`.

### v5.46
- **Live Bridge Pull Badge, Smart Preview & Clear Restore:**
  - Added a cyan **`⚡ Pulled Body+Face` / `⚡ Pulled Face`** badge in the JSON metadata bar (next to `Clear`) whenever a pulled animation is active.
  - Clicking **`X Clear`** while a Pulled animation is active clears the pull (Body KFS + `Inject: Face Only`) and restores whatever JSON was previously in the box before pulling.
  - Clicking the main **`▶ Face Preview`** button while `Pulled Body+Face` is active now automatically launches Combined Body + Face Preview without wiping the pulled JSON (`stopPreview(true)`).
  - Replaced unsupported `✕` glyph on the Clear button with clean `X`.

### v5.45
- **Save-to-Cutscene Pack Exporters (Moon Animator 2 & Phase Animator → In-Game `RBXCutscenes`):**
  - Added **🎬 Bake Cutscene Pack from Moon Save (In-Game)** button to the Moon Animator 2 card and **🎬 Bake Cutscene Pack from Phase Save (In-Game)** button to the Phase Animator card.
  - Reads both Body joints (reconstructing full hierarchical R6/R15 `BodyAnim` `KeyframeSequence`s) and all Face layers (`Decal.Texture`, `Decal.Transparency`, `BasePart.Size`, Motor6D motion via inverse orbit decomposition, plus Hybrid/Dual-Eye/Pupil/Multi-FX switches) straight from the edited Moon or Phase save and builds a ready-to-play `ReplicatedStorage.RBXCutscenes.<Name>` pack (`FaceData`, `FaceAssets`, `BodyAnim`, `BodyAnimId`, `Play`).
  - Completely overcomes Moon's `Export Rigs` and Phase's `KeyframeSequence` decal export limitations for in-game cutscenes!

### v5.44
- **Live Bridge UX Polish (`Pull Body + Face` & `Clear`):**
  - `🔥 Pull Body + Face (RBXMonkey)` no longer auto-starts preview immediately — it pulls and binds both Body KFS and Face JSON and sets `Inject: Body + Face` ON so you can inject directly or click Preview when ready.
  - `✕ Clear` now clears both the Face JSON and the pulled/bound Body KFS (and resets `Inject: Face Only`), keeping pulled data intact when pressing `Stop`.

### v5.43
- **Apex Animator Lossless Keyframe Optimization:**
  - Added `simplifyApexSamples` to `ApexInject` for both Face (`px/py/pz/rx/ry/rz` + `Size`) and Body curve channels, removing redundant collinear/flat keyframes with zero visual loss.
- **Phase Animator Safe Hold Deduplication (Body):**
  - Added exact-duplicate consecutive CFrame hold removal (`samePhaseCF`) on Phase Body tracks before delta-frame calculation, keeping timings 100% identical while shrinking save size.
- **Moon Animator 2 Full Body + Face Support (5th Animator):**
  - Re-enabled and redesigned the **Moon Animator 2** card (`☾ MOON ANIMATOR 2`, Lunar Indigo branding) with live `ServerStorage.MoonAnimator2Saves` auto-watcher.
  - Upgraded `MoonInject` with full **Full / Split / Hybrid / Dual Eyes / Pupils / Multi-FX (`1..8`)**, `Decal.Texture` (`Constant`), `Decal.Transparency` (`Constant`), `BasePart.Size` (`Linear`), Face Motor6D (`Rig/_joint`, `default = baseC1`, keyframe = `baseC1 * cf:Inverse()`), `OrigFace` auto-hide, and **Phase 3 Body + Face** injection (R6 & R15).
  - Clearly notes that Moon's native `Export Rigs` does not export decals in-game (use Cutscene Pack / `RBXFacePlayer` for in-game playback).

### v5.42
- **Styl Animator Keyframe Optimization & UI Order:**
  - Added lossless linear keyframe simplification (`simplifyStylKeys`) to `StylInject` for both Face (`px/py/pz/rx/ry/rz` + `Size`) and Body channels, removing redundant collinear/flat keyframes and omitting constant-zero channels (cuts timeline keyframe count by ~70–85% for smooth Styl playback & smaller exports).
  - Changed face transform sampling step from `1 / max(srcFps, stylFps)` to `1 / srcFps` so 60 FPS Styl projects don't duplicate 30 FPS samples unnecessarily.
  - Moved the **Styl Animator** card above **Advanced · Extra Exports** (`LayoutOrder = 6`) so all 4 animators (Eclipse, Apex, Phase, Styl) stay grouped cleanly together.

### v5.41
- **Fixed Styl Animator Hybrid FullFace Transparency Leak:**
  - Fixed a Lua `and/or` boolean ternary bug in `StylInject` (`(hybridRole == "FULL") and (not useSplit) or useSplit` evaluated to `true` when `useSplit == true`), which kept `RBXFullFaceDecal` visible (`Transparency = 0`) during Split/Eye+Mouth segments. Replaced with `(hybridRole == "SPLIT" and useSplit) or (hybridRole == "FULL" and not useSplit)`.

### v5.40
- **Styl Animator Helper Fix:** Fixed `findOriginalFaceDecal(head)` reference in `StylInject`.

### v5.39
- **Styl Animator Fix & Icon Polish:**
  - Fixed `StylInject` calling `parseJsonInput()` instead of `loadFaceData()` (and `C.activeSavedPackName`) which threw `attempt to call a nil value`.
  - Replaced unsupported `✦` glyph with `★` so the Styl Animator header & button icons render cleanly in Roblox Studio fonts.

### v5.38
- **Styl Animator Full Support (Body + Face Injection):**
  - Added dedicated **Styl Animator** card (`✦ STYL ANIMATOR`, vibrant Emerald/Mint branding) with live `ServerStorage.StylAnimator["Rig Animations"]` auto-watcher, Refresh/Switch navigation, and one-click injection.
  - Injects Full / Split / Hybrid / Dual Eyes / Pupils / Multi-FX (`1..8`) into Styl's native `Data_1..Data_N` JSON chunks (`180 KB` chunking) and `Scene` manifest (`prop:<path>::Texture`, `prop:<path>::Transparency`, `prop:<path>::Size`, plus `OrigFace` hiding).
  - Writes Motor6D face motion (`px/py/pz/rx/ry/rz` in degrees with continuous Euler unwrap) and supports **Phase 3 Body + Face** injection (`R6` & `R15` body bones via `Pose.CFrame` -> `doc.tracks[boneName]`), automatically clearing stale `Live` collab caches on inject.

### v5.37
- **Fixed Eclipse Body Offset & Rotation (`baseC0 * Pose.CFrame`):**
  - `EclipseKeyframeData` stores full `Motor6D.C0` (`baseC0 * Transform`), whereas `KeyframeSequence` `Pose.CFrame` stores relative `Transform`. Multiplied each body bone's `Pose.CFrame` by its rig's rest `baseC0` (`FaceAnim_BaseC0` or `Motor6D.C0`) when patching `EclipseKeyframeData`, eliminating the collapsed arm/leg offset in Eclipse Animator.

### v5.36
- **Fixed Eclipse Body Injection (`EclipseKeyframeData` JSON Cache Patching):**
  - When an Eclipse save already contains an `EclipseKeyframeData` chunk folder, Eclipse reads joint curves from `EclipseKeyframeData` rather than raw `Keyframe`/`Pose` children.
  - Added full 1-pass `EclipseKeyframeData` body track patching (exact 3×3 matrix → continuous quaternion `qrot_w/x/y/z` + unwrapped `ZYX` Euler `GraphCurves` + 160 KB chunking) so injected Body + Face curves now load immediately when re-opening the save in Eclipse Animator.

### v5.35
- **Kanır Live Studio Bridge — Phase 3 (Unified Body + Face Injection into Eclipse, Apex, and Phase Animator):**
  - Added `☑ Inject: Body + Face (Eclipse / Apex / Phase)` toggle button to the Live Bridge bar (automatically enabled when pulling Body + Face via RBXMonkey, and OFF by default for Face-Only workflows so existing animator body work is never overwritten unexpectedly).
  - **Eclipse Animator:** Merges non-face body `Pose` hierarchies (R6 & R15) from `boundBodyKfs` directly into the selected Eclipse `KeyframeSequence` (`EclipseAuthored = true`, preserving easing & extending `EclipseTimelineEnd`).
  - **Apex Animator:** Injects body joints (`Torso`, `Head`, `Left/Right Arm`, `Left/Right Leg`, R15 bones) into `payload.joints[boneName]` with continuous XYZ Euler unwrap + smooth linear Bezier handles and auto-extended `length`.
  - **Phase Animator:** Injects body joints into native `PhaseCompactV2` `"J"` tracks with exact delta frames + slot-10 `Motor6D.C1` (`baseC1 * cf:Inverse()`).

### v5.34
- **Kanır Live Studio Bridge — Phase 2 (`🔥 Pull Body + Face & Play (RBXMonkey)`):**
  - Added `🔥 Pull Body + Face & Play (RBXMonkey)` button to the Live Bridge bar (`cardJson`) calling `GET /pull_body_face`.
  - Automatically builds a full hierarchical Roblox `KeyframeSequence` (`KanirBridge_LiveBody` inside `Rig.AnimSaves`) from RBXMonkey's serialized bone CFrames + easing styles/directions, binds it to `boundBodyKfs`, loads the synced Face JSON, warms face textures, and starts Combined Body + Face Preview immediately.
- **Fixed Face Preload Before Preview (3D Decal GPU Warmer):**
  - Removed premature `pluginPreloadedUrls` caching on `Pull Face` that previously skipped GPU warming before preview.
  - Added a temporary in-frustum 3D Decal GPU warming pass (5 `RenderStepped` frames, invisible `Transparency = 0.98` decals, destroyed immediately on finish or cancel) to `preloadFaceDataAsync`, plus Output diagnostics (`[KanirFace -> Preload]`).
  - Upgraded **Saved Cutscene Pack** previews to run through `preloadFaceDataAsync` as well.
- **Dedicated Saved JSON Badge (`📦 Saved JSON: <Name>`):**
  - Added a dedicated amber `C.savedJsonPill` badge in the JSON metadata row (between the JSON stats and `Clear`) so Saved Cutscene Pack JSON previews are always clearly labeled without being overwritten by live text updates.
- **Clean UI Labels:** Removed raw IP/port strings (`127.0.0.1` / `:28766`) from visible UI labels.

### v5.33
- **Fixed Studio Live Bridge Localhost URL:** Switched Studio `HttpService` endpoint from `http://127.0.0.1:28766` (blocked by Roblox's private-IP rule) to `http://localhost:28766`, and added `[KanirFace -> LiveBridge]` error logging to Output.

### v5.32
- **Added Kanır Live Studio Bridge Client (Phase 1 — `127.0.0.1:28766`):**
  - Added a compact **Blender Live Bridge** bar at the top of the JSON card (`🔌 Check` + `⚡ Pull Face (Blender)`) inside a zero-extra-local `C.liveBridge` scope.
  - Pulls Face JSON directly from Blender's main-thread HTTP bridge without copy-pasting, automatically updates the JSON badge, preloads face textures in the background, and displays live Blender rig/FPS/RBXMonkey detection status.

### v5.31
- **Saved Cutscene Pack JSON Preview, Auto-Restore & Direct Re-Use:**
  - Clicking any **Saved Cutscene Pack** to preview now automatically populates the JSON panel with that pack's `FaceData` JSON (displaying an amber `👁 Saved Pack JSON: <Name>` badge) while backing up whatever JSON was previously in the box.
  - Pressing **Stop** cleanly restores the original JSON back into the panel.
  - While a Saved Cutscene Pack is active or paused (before pressing Stop), creating a new **Cutscene Pack** (e.g. combining it with a newly selected `KeyframeSequence`) or injecting into **Eclipse / Apex / Phase** directly uses that active Saved Pack JSON and displays a clear `[Saved Pack: <Name>]` confirmation notice.

### v5.30
- **Safe `xpcall` Error Guard & Standardized Diagnostic Logging Across All Injectors:**
  - Wrapped **Eclipse**, **Apex**, **Phase**, and **Cutscene Pack** actions in `C.runSafe` (`xpcall` + `debug.traceback`) so any runtime error is immediately printed to Studio Output with full stack trace and displayed in red on the plugin status bar instead of failing silently.
  - Added standardized 1-line `[KanirFace -> Eclipse/Apex/Phase/Cutscene] OK` diagnostic summaries (including detected `R6`/`R15` rig type, source FPS → target FPS, keys, and duration) to Studio Output.
  - Fixed a variable-order bug in Eclipse injection where `ensurePluginExtraLayersFromData(head, data)` was called before `head` was resolved.

### v5.29
- **Fixed Apex Animator Injector Crash (`injectApexJointAndScale`):**
  - Fixed a nil-length runtime error (`return #jointKeys` → `return #dense`) in `injectApexJointAndScale` that caused Apex injection to abort right after stopping preview.

### v5.28
- **Fixed Phase Animator Delta-Frame Keyframe Timing (`PhaseCompactV2`):**
  - Discovered that `PhaseCompactV2` stores keyframe timestamps (`k[1]`) as **delta frames** (`curFrame - prevFrame`) rather than absolute frame indices. Writing absolute frames caused animations to stretch out across the timeline, clip keys past the end frame, and desync face layer visibility.
  - Updated all injected Phase Animator tracks (`"J"` Motor6D poses, `"P"` `Size` scale curves, and `"P"` `Texture` / `Transparency` swaps) to emit exact delta frames (`curFrame - prevFrame`), achieving 1:1 timing, snappy squash & stretch, and zero disappearing faces matching the Blender & Cutscene previews.

### v5.27
- **Fixed Phase Animator Joint Movement (`C1 * Transform:Inverse()` Keyframe Slot):**
  - Added Phase Animator's native slot-10 `Motor6D.C1` target CFrame (`baseC1 * Transform:Inverse()`) to every non-identity face joint (`"J"`) keyframe so 2D face shifts, roll rotations, and 360° head orbits evaluate smoothly in Phase Animator's Studio Edit viewport.

### v5.26
- **Fixed Phase Animator Auto-Added Layer Detection (`PhaseRefLedger` Required Attributes):**
  - Discovered that Phase Animator requires 4 metadata attributes (`StableGuid`, `DisplayName`, `OldPath`, `ClassName`) on every `PhaseRefLedger` `ObjectValue` (`r0001..rXXXX`) — without them, newly injected Decal `"I"` and Part `Size` `"P"` tracks were silently skipped on load.
  - Now automatically stamps all 4 required `PhaseRefLedger` attributes on both newly created and existing ref entries so all face layers (Full, Eye, Dual Eyes, Pupil, Mouth, Multi-FX, `Head.face`, and 2D Scale) load 100% automatically in Phase Animator without manually adding a single Decal or property track first.

### v5.25
- **Native Phase Animator 180 KB Chunking (`DataChunks`), Journal Reading & DJB2 Checksum:**
  - Replaced keyframe thinning with Phase Animator's own native chunking protocol (`__PHASE_ANIMATOR_CHUNKED_V2__` + `DataChunks/0001..N` at 180,000 bytes per chunk) so even very long, 60 FPS, 9-channel face animations inject with **zero keyframe loss** (up to 4 MB).
  - Added support for reading both chunked saves and `_PhaseSaveJournalV1` journaled revisions (`PhaseAnimatorActiveRevision`) seamlessly.
  - Added Phase Animator's native DJB2 `ContentHash` checksum generation (`%08x`) and matched `P` track `[12]/[13]` target/default slots for 100% parity with Phase Animator Lite & Pro.

### v5.24
- **Unique Decal Naming per Face Layer (`RBX*FaceDecal`):**
  - Renamed face layer Decals inside `RBX*Part` from generic `FaceDecal` to unique, self-describing names (`RBXFullFaceDecal`, `RBXEyeFaceDecal`, `RBXLeftEyeFaceDecal`, `RBXRightEyeFaceDecal`, `RBXPupilFaceDecal`, `RBXLeftPupilFaceDecal`, `RBXRightPupilFaceDecal`, `RBXMouthFaceDecal`, `RBXExtraFaceDecal1`, `RBXExtraFaceDecal2`, ...) so external animators (Phase Animator, Apex, Eclipse) and Explorer show every face channel cleanly without name collisions.
  - Updated all plugin & runtime Decal lookups to `FindFirstChildOfClass("Decal")` for 100% backward compatibility with existing rigs, and automatically migrates legacy `FaceDecal` names on setup/injection.
- **Complete Native Phase Animator Decal Property Set:**
  - Automatically ensures `Face` (`NormalId.Front`) and `Color3` (`[1, 1, 1]`) property tracks exist alongside `Texture` and `Transparency` under every injected Decal `"I"` track so Phase Animator loads and plays all face channels (Eye, Dual Eyes, Pupil, Mouth, Extra FX, Full Face) reliably.

### v5.23
- **Fixed Phase Animator Property / Decal Track Loading & Ordering:**
  - Fixed `PhaseRefLedger` ID collision check (now scans both `PhaseRefLedger` and `rf.paths` before allocating `rXXXX` IDs so Rig/Motor refs are never overwritten).
  - Matched Phase Animator's exact native `"I"` Item + `"P"` Property schema (`targetInst.Name`, `null` slots `[12..14]`, `"key_"` keyframe ID prefix) and automatically reorders/reindexes all `"P"` tracks directly beneath their parent Joint/Item track.
  - Clears stale `PhaseAnimatorAutosaves` entries matching the injected project's GUID so Phase Animator always opens the freshly injected save instead of an older autosave snapshot.

### v5.22
- **Phase Animator Automatic `Transparency` Tracks & `Scale` Decal Binding:**
  - Automatically generates paired `Transparency` / `ImageTransparency` (`0` when active, `1` when empty) property tracks alongside `Texture` / `Image` on every face layer (`FullFace`, `Eye`, `LeftEye`, `RightEye`, `Pupil`, `LeftPupil`, `RightPupil`, `Mouth`, `Extra`) and on `Head.face`, sharing the same Phase `I` Item track & property group (`pi`).
  - Populated `Size` (`Scale`) track `sd` metadata with each face Part's `FaceDecal` reference to match Phase Animator's native Part property schema.

### v5.21
- **Fixed Phase Animator 200 KB `StringValue` Limit Overflow:**
  - Added lossless pose & scale keyframe deduplication, compact key IDs (`kfN`), 4-decimal rounding, and smart `0.95 rad` orbit subdivision for Phase Animator injection — drastically shrinking JSON payload size while keeping every expression swap and motion intact.
  - Added a 195 KB automatic progressive thinning safety net on dense face joint/scale tracks (always preserving 100% of Decal texture swaps) so long multi-channel animations never hit Roblox's 200,000-byte `StringValue.Value` ceiling.

### v5.20
- **Added Native Phase Animator Support (`ServerStorage.PhaseAnimatorSaves`):**
  - Auto-discovers and live-watches **Phase Animator** (`PhaseCompactV2`) save folders inside `ServerStorage.PhaseAnimatorSaves`.
  - Non-destructively injects Blender face `Motor6D` joint transforms (`"J"` tracks, 12-component CFrame matrices with smooth 360° orbit subdivision), `BasePart.Size` 2D squash & stretch scaling (`"P"` Vector3 tracks), and `Decal.Texture` / `ImageLabel.Image` expression swaps (`"I"` Item + `"P"` string tracks) for Full, Split, Hybrid, Dual Eyes, Pupil Eye, and Extra FX channels — while preserving existing body animation, automatically registering new instances in `PhaseRefLedger` + `rf.paths`, hiding the original `Head.face` Decal, and updating save attributes (`DurationFrames`, `TrackCount`, `KeyCount`, `Bytes`, `PhaseRefLedgerCount`).
  - Added a dedicated **Phase Animator** UI card with distinct Neon Violet / Deep Indigo styling (`◈ PHASE ANIMATOR`).

### v5.19
- **Fixed Studio Face Preloading (GPU Texture Warmer + Always-Visible Progress Bar):**
  - Preload now warms every unique face Decal texture through live `1x1` `ImageLabel`s inside the plugin widget alongside `ContentProvider:PreloadAsync` and waits for `IsLoaded` (capped at 1.5s) so Studio actually decodes textures into GPU memory before playback starts (eliminating blank-frame flashes on first swap).
  - Moved the preload progress bar to a sticky floating position above the bottom status bar so it remains visible regardless of scroll position (Card 2, Card 3 Combined Preview, or Cutscene Packs).
- **Apex Animator 360° Orbit Euler Continuity Fix:**
  - Resolved the `±90°` (`±1.57 rad`) Euler gimbal flip when injecting `360°` head-orbit yaw motions into Apex Animator `joints`, keeping `rx / ry / rz` smooth all the way across `±180°`.
- **Distinct Branded UI for Eclipse & Apex Animator Cards:**
  - Styled **Eclipse Animator** with warm solar amber/gold accents (`☀ ECLIPSE ANIMATOR`) and **Apex Animator** with electric cyan/slate accents (`⚡ APEX ANIMATOR`) so both sections are immediately distinguishable at a glance.
  - Replaced unsupported `▾` glyph on the Switch button (`Switch ›` / `Değiştir ›`) to prevent missing-character box (`□`) rendering.

### v5.18
- **Added Native Apex Animator Support (`__ApexAnimatorSaves`):**
  - Auto-discovers and live-watches Apex Animator `Configuration` saves (`Apex_Save` Zstd + Base64 JSON) inside any Rig's `__ApexAnimatorSaves` folder in `Workspace`.
  - Non-destructively injects Blender face `Motor6D` transforms (`joints`), `BasePart.Size` 2D squash & stretch scaling (`props`), and `Decal.Texture` expression swaps (`props`) for Full, Split, Hybrid, Dual Eyes, Pupil Eye, and Extra FX channels — while preserving existing body animation and hiding the original `Head.face` Decal cleanly.
  - Refactored Apex and layout locals into scoped blocks to stay comfortably within Luau's 200 top-level local register limit.

---

## Blender Add-on

### v3.28.0
- **Non-Destructive `target_fps` Resampling on Live Bridge (`/pull_face?target_fps=N` & `/pull_body_face?target_fps=N`):**
  - Added `target_fps` support to `_create_export_bake_session` / `_step_export_bake_session` / `build_export_payload_json` using Blender subframe evaluation (`scene.frame_set(f_int, subframe=f_sub)`).
  - Resamples Face JSON and thins dense Body keyframes when downsampling (e.g. `60 -> 30 FPS`) or smoothly samples F-Curve subframes when upsampling (`30 -> 60 FPS`) without ever mutating the user's Blender scene FPS or keyframes!

### v3.27.0
- **Live Bridge Phase 2 — Unified Body + Face Pulling (`GET /pull_body_face`):**
  - Added `GET /pull_body_face` endpoint invoking installed RBXMonkey `animation.serialization.serialize(armature)` alongside 1-pass Face JSON baking so Roblox Studio can pull Body + Face together in a single click.

### v3.26.0
- **Added Kanır Live Studio Bridge (`live_bridge.py` · `127.0.0.1:28766` — Phase 1):**
  - Added a main-thread-safe localhost HTTP bridge driven by `bpy.app.timers` with `GET /health` and `GET /pull_face` endpoints so Roblox Studio can pull Face JSON directly with 1 click.
  - Added automatic **RBXMonkey** (`roblox_animations_importer_exporter`) detection in the Export tab (`RBXMonkey Detected · Body+Face Ready` vs `Face Only`) preparing for Phase 2 unified Body + Face pulling.
  - Cleanly shuts down the local socket on add-on unregister/reload.

### v3.25.0
- **Non-Freezing 1-Pass Chunked JSON Baking + Live Progress Bar (`Copy for Studio`):**
  - Refactored bone-transform baking into a **1-pass union-frame baker** (evaluates each frame once across all active bones instead of once per bone — up to **11× faster** on multi-channel / Multi-FX rigs).
  - Converted **Copy for Studio** (`rbxfa.copy_keyframes_clipboard`) into a smooth **Modal Timer** operator (`8 frames/tick`, `ESC` to cancel) with a live progress bar & frame counter directly beneath the Copy button in both the Export and Settings panels so Blender never freezes during export.

### v3.24.0
- **Expanded Stress-Test Coverage (Extreme Roll, Edge Bounds, Scale Pop, 1F Spike & Hard-Cut Ghosting):**
  - Added **180° / 360° full 2D roll spin**, **vertical forehead/chin edge extremes (`ny = ±0.42`)**, and **extreme scale pops (`0.22x` → `2.15x`)** to Stage 1.
  - Added a **Single-Frame Expression Spike** (3 consecutive 1-frame swaps) to test sub-step rounding across Studio animators.
  - Added **Stage 7: Hard-Cut Ghosting Stress** (`Full → Dual → Pupil → Multi-FX` rapid 4-frame hard switches with simultaneous pose/scale jumps).
- **Built-in Diagnostic & Error Logger (`Copy Debug / Diagnostic Log`):**
  - Added in-memory & Blender System Console diagnostic/error logging (`diag_log` + `try/except traceback`) across Export Clipboard, Export JSON, and Stress-Test Generator, plus a 1-click **Copy Debug / Diagnostic Log** button in the Settings tab.

### v3.23.0
- **Stronger Squash & Stretch in Stress-Test Generator:**
  - Amplified 2D squash & stretch scale ranges (`0.44x – 1.76x`) across Full Face, Split Eye+Mouth, Rapid Micro-Blinks, Dual Eyes, Pupil Eye, and Multi-FX beats so scale curves are unmistakably clear when verifying Eclipse, Apex, Phase, and Cutscene playback.

### v3.22.0
- **Expanded Stress-Test Animation Generator (Multi-FX, Micro-Blinks & Blank Gap):**
  - **Multi-FX Concurrent Stack (1–3 Layers):** Added a configurable `Concurrent FX Layers (1-3)` slider (`rbx_test_extra_layers`, default `3`) that automatically bumps `rbx_extra_layer_count` and animates up to 3 independent Extra/FX layers (`Extra_Ctrl`, `Extra_Ctrl_2`, `Extra_Ctrl_3`) simultaneously with staggered entry, independent squash/stretch, counter-rotations, and 360° orbit wraps.
  - **Rapid 2–3 Frame Micro-Blink Burst:** Automatically finds a closed/blink eye asset and injects a double `2F closed -> 3F open -> 2F closed` micro-blink burst with squash/stretch to stress-test sub-step keyframe and delta-frame accuracy across Studio animators.
  - **Mid-Animation Blank Gap Stage:** Inserts a clean neutral gap where all face slots drop to `0` to verify original `Head.face` Decal restore and clean re-hiding when the next stage starts.
  - Updated `Clear Face Keyframes` to also clear and reset all `Extra_Ctrl_2..8` control bones.

### v3.21.0
- **Upgraded One-Click Full Test Animation Generator:**
  - **Smart Organized Pack Matching (`pack/`):** Automatically categorizes and pulls matching Full Faces, Single Eyes, genuine `(Left, Right)` Dual Eye pairs, Eye Backgrounds (scleras), Combined Master Pupils, genuine `(Left, Right)` Pupil pairs, Mouths, and Extra FX directly from organized `pack/` folders (copying only selected test PNGs cleanly into `TestPack/` subfolders without duplicating existing assets).
  - **360° Head Orbit + Local Motion Choreography:** Automatically unlocks 360° head limits (`rbx_face_limit_enabled = False`) and combines subtle front-face shifts, 2D roll rotation, squash & stretch scaling, cheek-peek wraps, and a full 360° head-orbit sweep across all 5 test stages.

### v3.20.0
- **Added Dedicated `Settings` (`Ayarlar`) Tab:**
  - Moved the `TR / EN` language selector into the new Settings tab (accessible with or without a character selected).
  - Added the **Auto Full Test Animation (All Modes)** generator with `Random` / `Sequential` order modes, configurable step length (frames), motion/FX toggles, 1-click **Clear Face Keyframes**, and automatic enabling of all export channels (including `Scale`) for instant Studio testing.
