-- Kanır RBX Face Importer — All-in-One Roblox Studio Plugin (v5.50)
-- Tab 1 (Main): Clean Head Decal OR Motor6D Rig Setup, Video-Style Timeline Scrubber, Unlimited JSON File Import, Combined Preview & Unified Cutscene Pack, Eclipse & Apex Animator Export
-- Tab 2 (Side): Facepack Decal -> Transparent PNG (name_id.png) Exporter
-- Clean head decal workflow inspired by mr-xen0
-- Languages: TR / EN

local Selection = game:GetService("Selection")
local HttpService = game:GetService("HttpService")
local RunService = game:GetService("RunService")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local ServerStorage = game:GetService("ServerStorage")
local ContentProvider = game:GetService("ContentProvider")
local StudioService = game:GetService("StudioService")
local SoundService = game:GetService("SoundService")

local function playWarnSound()
	pcall(function()
		local s = Instance.new("Sound")
		s.SoundId = "rbxassetid://4590662766"
		s.Volume = 0.35
		s.PlaybackSpeed = 1.05
		SoundService:PlayLocalSound(s)
		task.delay(2.5, function()
			pcall(function() s:Destroy() end)
		end)
	end)
end

local BRIDGE_URL = "http://localhost:28765/export"
local BRIDGE_HEALTH_URL = "http://localhost:28765/health"

-- ============================================================================
-- RUNTIME MODULE SOURCE (installed into ReplicatedStorage.RBXFacePlayer)
-- ============================================================================
local PLAYER_MODULE_SOURCE = [[
-- RBXFacePlayer (v4.14): Plays Blender / Cutscene Pack face animations on any R6/R15 character.
-- Supports BOTH Clean Head Decal mode (zero extra parts/Motor6Ds) AND Animated Motor6D mode!
--
-- === QUICK CUTSCENE & AI SCRIPTER GUIDE ===
--   local ReplicatedStorage = game:GetService("ReplicatedStorage")
--   local RBXFacePlayer = require(ReplicatedStorage:WaitForChild("RBXFacePlayer"))
--
--   -- 1) Play any Cutscene Pack by name & chain with :Wait():
--   RBXFacePlayer.PlayPack(characterRig, "IntroScene", false):Wait()
--   RBXFacePlayer.PlayPack(characterRig, "BossLaugh", false):Wait()
--
--   -- 2) Idle Blink + Damage Reaction (auto-pauses during cutscenes & auto-resumes after!):
--   local idle = RBXFacePlayer.StartIdle(characterRig, {
--       defaultEye = "rbxassetid://EYE_ID",
--       defaultMouth = "rbxassetid://MOUTH_ID",
--       blinkEye = "rbxassetid://BLINK_ID",
--       eyeOffset = { x = 0, y = 0, sx = 1, sy = 1, rot = 0 }, -- optional transform
--   })
--   -- Or auto-read default textures + Blender transforms directly from a FaceData / Cutscene Pack:
--   -- local idle = RBXFacePlayer.StartIdle(characterRig, ReplicatedStorage.RBXCutscenes.MyIdle)
--   RBXFacePlayer.BindHealthReaction(characterRig, { eye = "rbxassetid://HURT_EYE", mouth = "rbxassetid://HURT_MOUTH" }, 0.6)
--
--   -- 3) Play body AnimationId + FaceData manually, or sync with an existing AnimationTrack:
--   local cs = RBXFacePlayer.PlayCutscene(characterRig, "rbxassetid://BODY_ANIM_ID", faceData, false)
--   -- Controls: cs:Pause() / cs:Resume() / cs:Wait() / cs:Stop() / cs.Completed:Connect(fn)
--
--   -- 4) Multiplayer Best Practice (Server -> Client):
--   --   Server: CutsceneRemote:FireAllClients(characterRig, "IntroScene", false)
--   --   Client (LocalScript): CutsceneRemote.OnClientEvent:Connect(function(rig, packName, looped)
--   --       RBXFacePlayer.PlayPack(rig, packName, looped)
--   --   end)
--   --   (Running face Heartbeat updates on Client avoids 60Hz Motor6D/Part replication lag!)

export type LayerTransform = {
	x: number?,
	y: number?,
	sx: number?,
	sy: number?,
	rot: number?,
}

export type ExpressionConfig = {
	face: (string | number)?,
	eye: (string | number)?,
	mouth: (string | number)?,
	pupil: (string | number)?,
	extra: (string | number)?,
	faceOffset: LayerTransform?,
	eyeOffset: LayerTransform?,
	mouthOffset: LayerTransform?,
	pupilOffset: LayerTransform?,
	extraOffset: LayerTransform?,
	faceTransform: LayerTransform?,
	eyeTransform: LayerTransform?,
	mouthTransform: LayerTransform?,
	pupilTransform: LayerTransform?,
	extraTransform: LayerTransform?,
}

export type IdleConfig = {
	faceData: any?,
	defaultFace: (string | number)?,
	defaultEye: (string | number)?,
	defaultMouth: (string | number)?,
	defaultPupil: (string | number)?,
	face: (string | number)?,
	eye: (string | number)?,
	mouth: (string | number)?,
	pupil: (string | number)?,
	blinkEye: (string | number)?,
	blinkIntervalMin: number?,
	blinkIntervalMax: number?,
	blinkDuration: number?,
	faceOffset: LayerTransform?,
	eyeOffset: LayerTransform?,
	mouthOffset: LayerTransform?,
	pupilOffset: LayerTransform?,
	faceTransform: LayerTransform?,
	eyeTransform: LayerTransform?,
	mouthTransform: LayerTransform?,
	pupilTransform: LayerTransform?,
	eyeSequence: { { url: (string | number)?, id: (string | number)?, hold: number? } }?,
	eyeOrder: { number }?,
}

export type SignalConnection = {
	Connected: boolean,
	Disconnect: (self: SignalConnection) -> (),
}

export type SimpleSignal = {
	Connect: (self: SimpleSignal, fn: (...any) -> ()) -> SignalConnection,
	Once: (self: SimpleSignal, fn: (...any) -> ()) -> SignalConnection,
	Wait: (self: SimpleSignal) -> ...any,
}

export type CutsceneHandle = {
	Track: AnimationTrack?,
	FaceHandle: CutsceneHandle?,
	Duration: number,
	Completed: SimpleSignal,
	IsPlaying: (self: CutsceneHandle) -> boolean,
	Pause: (self: CutsceneHandle) -> (),
	Resume: (self: CutsceneHandle) -> (),
	Wait: (self: CutsceneHandle) -> boolean,
	Stop: (self: CutsceneHandle, silent: boolean?) -> (),
}

export type IdleHandle = {
	Pause: (self: IdleHandle) -> (),
	Resume: (self: IdleHandle) -> (),
	Stop: (self: IdleHandle) -> (),
}

local HttpService = game:GetService("HttpService")
local RunService = game:GetService("RunService")
local ContentProvider = game:GetService("ContentProvider")
local ReplicatedStorage = game:GetService("ReplicatedStorage")

local RBXFacePlayer = {}
local preloadedUrls = {}
local cachedDecalsByUrl = {}
local activeByHead = setmetatable({}, { __mode = "k" })
local activeIdleByHead = setmetatable({}, { __mode = "k" })
local activeReactionTokenByHead = setmetatable({}, { __mode = "k" })
local lastStaticByHead = setmetatable({}, { __mode = "k" })
local applyStaticExpressionInternal = nil

local function createSignal(): SimpleSignal
	local listeners = {}
	local sig = {}

	local function addListener(fn, once)
		local conn = { Connected = true }
		local entry = { fn = fn, once = once, connected = true, conn = conn }
		table.insert(listeners, entry)
		function conn:Disconnect()
			if not entry.connected then return end
			entry.connected = false
			conn.Connected = false
			for i = #listeners, 1, -1 do
				if listeners[i] == entry then
					table.remove(listeners, i)
					break
				end
			end
		end
		return conn
	end

	function sig:Connect(fn)
		return addListener(fn, false)
	end

	function sig:Once(fn)
		return addListener(fn, true)
	end

	function sig:Wait()
		local thread = coroutine.running()
		sig:Once(function(...)
			if coroutine.status(thread) == "suspended" then
				task.spawn(thread, ...)
			end
		end)
		return coroutine.yield()
	end

	function sig:_fire(...)
		local snapshot = table.clone(listeners)
		for _, entry in ipairs(snapshot) do
			if entry.connected then
				if entry.once then
					entry.connected = false
					entry.conn.Connected = false
					for i = #listeners, 1, -1 do
						if listeners[i] == entry then
							table.remove(listeners, i)
							break
						end
					end
				end
				task.spawn(entry.fn, ...)
			end
		end
	end

	return sig :: any
end

local function restoreIdleOrReset(head)
	if not head or not head.Parent then return end
	local idle = activeIdleByHead[head]
	if idle and idle._applyCurrent then
		idle._applyCurrent()
	elseif lastStaticByHead[head] and applyStaticExpressionInternal then
		applyStaticExpressionInternal(head, lastStaticByHead[head])
	else
		RBXFacePlayer.ResetFace(head)
	end
end

local function indexDecalsInFolder(folder, map)
	if not folder then return end
	for _, ch in ipairs(folder:GetChildren()) do
		if ch:IsA("Decal") and ch.Texture ~= "" and not map[ch.Texture] then
			map[ch.Texture] = ch
		end
	end
end

function RBXFacePlayer.Preload(animDataOrJson, assetsFolder)
	local data = animDataOrJson
	if typeof(data) == "string" then
		local ok, decoded = pcall(function() return HttpService:JSONDecode(data) end)
		if not ok or type(decoded) ~= "table" then return 0 end
		data = decoded
	end

	-- Index any pre-saved Decal instances from Cutscene.FaceAssets or ReplicatedStorage.RBXFaceCache
	local folderDecals = {}
	indexDecalsInFolder(assetsFolder, folderDecals)
	indexDecalsInFolder(ReplicatedStorage:FindFirstChild("RBXFaceCache"), folderDecals)

	local toLoadDecals = {}
	local toLoadUrls = {}
	local seen = {}

	local function enqueueUrl(url)
		if type(url) ~= "string" or url == "" or preloadedUrls[url] or seen[url] then
			return
		end
		seen[url] = true
		local dec = folderDecals[url] or cachedDecalsByUrl[url]
		if not dec then
			dec = Instance.new("Decal")
			dec.Name = "RBXFacePreload"
			dec.Face = Enum.NormalId.Front
			dec.Texture = url
			cachedDecalsByUrl[url] = dec
		end
		table.insert(toLoadDecals, dec)
		table.insert(toLoadUrls, url)
	end

	if assetsFolder then
		for _, ch in ipairs(assetsFolder:GetChildren()) do
			if ch:IsA("Decal") and ch.Texture ~= "" then
				enqueueUrl(ch.Texture)
			end
		end
	end

	if type(data) == "table" then
		local function collect(track)
			if type(track) ~= "table" then return end
			for _, kf in ipairs(track) do
				enqueueUrl(kf and kf.roblox_texture_url)
			end
		end
		collect(data.face_keyframes)
		collect(data.eye_keyframes)
		collect(data.left_eye_keyframes)
		collect(data.right_eye_keyframes)
		collect(data.pupil_keyframes)
		collect(data.left_pupil_keyframes)
		collect(data.right_pupil_keyframes)
		collect(data.extra_keyframes)
		if type(data.extra_layers) == "table" then
			for _, exLyr in ipairs(data.extra_layers) do
				if type(exLyr) == "table" then collect(exLyr.keyframes) end
			end
		end
		collect(data.mouth_keyframes)
	end

	if #toLoadDecals > 0 then
		pcall(function()
			ContentProvider:PreloadAsync(toLoadDecals)
		end)
		for _, url in ipairs(toLoadUrls) do
			preloadedUrls[url] = true
		end
	end
	return #toLoadDecals
end

local LIMIT_X = 0.32
local LIMIT_Y = 0.28

local function clamp(v, lo, hi)
	if v < lo then return lo end
	if v > hi then return hi end
	return v
end

function RBXFacePlayer.FindHead(target)
	if not target then return nil end
	if target:IsA("BasePart") and target.Name == "Head" then
		return target
	end
	local cur = target
	while cur and cur ~= workspace and cur ~= game do
		if cur:IsA("Model") then
			local h = cur:FindFirstChild("Head")
			if h and h:IsA("BasePart") then return h end
		end
		cur = cur.Parent
	end
	local desc = target:FindFirstChild("Head", true)
	if desc and desc:IsA("BasePart") then return desc end
	return nil
end

local function getHeadRadius(head, zOffsetExtra)
	local mesh = head:FindFirstChildOfClass("SpecialMesh")
	local zScale = (mesh and mesh.Scale.Z) or 1.0
	-- R6 SpecialMesh (MeshType.Head) front apex is at 0.50 * Size.Z * Scale.Z
	local factor = (mesh and mesh.MeshType == Enum.MeshType.Head) and 0.50 or 0.50
	return head.Size.Z * factor * zScale + (zOffsetExtra or 0.006)
end

local function ensureMotorDecalLayer(head, partName, motorName, zOffsetExtra)
	local rigModel = head.Parent or head
	local mesh = head:FindFirstChildOfClass("SpecialMesh")
	local xScale = (mesh and mesh.Scale.X) or 1.0
	local yScale = (mesh and mesh.Scale.Y) or 1.0
	local radius = getHeadRadius(head, zOffsetExtra)
	local baseW = (mesh and (head.Size.Z * xScale) or head.Size.X) * 0.81
	local baseH = head.Size.Y * yScale * 0.81

	-- Migrate any old part that was parented under Head up to rigModel (standard R6/R15 Motor6D hierarchy for Eclipse/Moon/rbxmonkey!)
	local fp = rigModel:FindFirstChild(partName)
	local oldUnderHead = head:FindFirstChild(partName)
	if oldUnderHead and oldUnderHead ~= fp then
		if fp then
			oldUnderHead:Destroy()
		else
			oldUnderHead.Parent = rigModel
			fp = oldUnderHead
		end
	end

	if not fp then
		fp = Instance.new("Part")
		fp.Name = partName
		fp.Transparency = 1
		fp.CanCollide = false
		fp.CanQuery = false
		fp.CanTouch = false
		fp.Massless = true
		fp.CastShadow = false
		fp.Anchored = false
		fp.Size = Vector3.new(baseW, baseH, 0.001)
		fp.CFrame = head.CFrame * CFrame.new(0, 0, -radius)
		fp.Parent = rigModel
	else
		fp.Size = Vector3.new(baseW, baseH, 0.001)
		local oldMesh = fp:FindFirstChildOfClass("SpecialMesh")
		if oldMesh then oldMesh:Destroy() end
		local oldWeld = fp:FindFirstChild("OrbitWeld")
		if oldWeld then oldWeld:Destroy() end
		local oldGui = fp:FindFirstChild("FaceGui")
		if oldGui then oldGui:Destroy() end
	end

	local motor = head:FindFirstChild(motorName)
	if not motor or not motor:IsA("Motor6D") then
		if motor then motor:Destroy() end
		motor = Instance.new("Motor6D")
		motor.Name = motorName
		motor.Parent = head
	end
	motor.Part0 = head
	motor.Part1 = fp
	motor.C0 = CFrame.new(0, 0, 0)
	motor.C1 = CFrame.new(0, 0, radius)
	motor.Transform = CFrame.new()

	local decalName = (partName == "RBXExtraPart" and "RBXExtraFaceDecal1")
		or (string.match(partName, "^RBXExtraPart_(%d+)$") and ("RBXExtraFaceDecal" .. string.match(partName, "^RBXExtraPart_(%d+)$")))
		or (partName == "RBXFullFacePart" and "RBXFullFaceDecal")
		or (string.sub(partName, -4) == "Part" and (string.sub(partName, 1, -5) .. "FaceDecal"))
		or (partName .. "FaceDecal")
	local decal = fp:FindFirstChildOfClass("Decal")
	local decalZ = (partName:find("Pupil") and 6) or (partName == "RBXMouthPart" and 4) or (partName:find("Eye") and 3) or 2
	if not decal or not decal:IsA("Decal") then
		decal = Instance.new("Decal")
		decal.Name = decalName
		decal.Face = Enum.NormalId.Front
		decal.Transparency = 0
		decal.ZIndex = decalZ
		decal.Texture = ""
		decal.Parent = fp
	else
		if decal.Name == "FaceDecal" then decal.Name = decalName end
		decal.ZIndex = decalZ
		decal.Transparency = 0
	end

	return fp, motor, decal
end

local function findLayerPart(head, partName)
	local rigModel = head.Parent
	return (rigModel and rigModel:FindFirstChild(partName)) or head:FindFirstChild(partName)
end

local function updateMotorDecalLayer(head, partName, motorName, texUrl, x, y, sx, sy, limitEnabled, rot)
	local fp = findLayerPart(head, partName)
	if not fp then return end
	local decal = fp:FindFirstChildOfClass("Decal")
	local motor = head:FindFirstChild(motorName)
	-- Hide legacy Decal so all Motor6D face layers use SurfaceGui with strict ZOffset (never z-fights from any camera angle!)
	if decal then
		if decal.Texture ~= "" then decal.Texture = "" end
		if decal.Transparency ~= 1 then decal.Transparency = 1 end
	end
	local oldPupilGui = fp:FindFirstChild("PupilGui")
	if oldPupilGui then oldPupilGui:Destroy() end

	local sg = fp:FindFirstChild("FaceLayerGui")
	local img = sg and sg:FindFirstChild("LayerImg")
	if not texUrl or texUrl == "" then
		if sg and sg:IsA("SurfaceGui") then sg.Enabled = false end
		if img and img:IsA("ImageLabel") and img.Image ~= "" then img.Image = "" end
		return
	end

	local exIdx = tonumber(partName:match("^RBXExtraPart_(%d+)$"))
	local zOff = (exIdx and (7 + exIdx))
		or (partName:find("Extra") and 8)
		or (partName == "RBXMouthPart" and 7)
		or (partName:find("Pupil") and 5)
		or (partName:find("Eye") and 2)
		or 1
	if not sg or not sg:IsA("SurfaceGui") then
		sg = Instance.new("SurfaceGui")
		sg.Name = "FaceLayerGui"
		sg.Face = Enum.NormalId.Front
		sg.LightInfluence = 1
		sg.SizingMode = Enum.SurfaceGuiSizingMode.PixelsPerStud
		sg.PixelsPerStud = 200
		sg.ZOffset = zOff
		sg.AlwaysOnTop = false
		sg.ClipsDescendants = false
		sg.Parent = fp
	else
		if sg.ZOffset ~= zOff then sg.ZOffset = zOff end
	end
	if not img or not img:IsA("ImageLabel") then
		img = Instance.new("ImageLabel")
		img.Name = "LayerImg"
		img.Size = UDim2.fromScale(1, 1)
		img.BackgroundTransparency = 1
		img.ScaleType = Enum.ScaleType.Stretch
		img.Parent = sg
	end
	sg.Enabled = true
	if img.Image ~= texUrl then img.Image = texUrl end
	if img.ImageTransparency ~= 0 then img.ImageTransparency = 0 end

	local mesh = head:FindFirstChildOfClass("SpecialMesh")
	local xScale = (mesh and mesh.Scale.X) or 1.0
	local yScale = (mesh and mesh.Scale.Y) or 1.0
	local headH = head.Size.Y * yScale

	local nx = x or 0
	local ny = y or 0
	if limitEnabled then
		nx = clamp(nx, -LIMIT_X, LIMIT_X)
		ny = clamp(ny, -LIMIT_Y, LIMIT_Y)
	end

	local yaw = nx * 1.48
	local yPos = ny * headH * 0.96
	local targetCF = CFrame.Angles(0, yaw, 0) * CFrame.new(0, yPos, 0) * CFrame.Angles(0, 0, rot or 0)

	if motor and motor:IsA("Motor6D") then
		-- Updating C0 works identically in BOTH Studio Edit Mode and Live Play Mode!
		local zExtra = (exIdx and (0.036 + (exIdx - 1) * 0.002))
			or (partName == "RBXExtraPart" and 0.036)
			or (partName == "RBXPupilPart" and 0.032)
			or (partName == "RBXLeftPupilPart" and 0.0324)
			or (partName == "RBXRightPupilPart" and 0.0328)
			or (partName == "RBXMouthPart" and 0.022)
			or (partName == "RBXRightEyePart" and 0.020)
			or (partName == "RBXLeftEyePart" and 0.019)
			or (partName == "RBXEyePart" and 0.018)
			or 0.015
		motor.Transform = CFrame.new()
		motor.C0 = targetCF
		motor.C1 = CFrame.new(0, 0, getHeadRadius(head, zExtra))
	end

	local baseW = (mesh and (head.Size.Z * xScale) or head.Size.X) * 0.81
	local baseH = head.Size.Y * yScale * 0.81
	fp.Size = Vector3.new(math.max(0.05, baseW * (sx or 1)), math.max(0.05, baseH * (sy or 1)), 0.001)
end

local function ensureCleanDecalLayer(head, decalName, zIndex)
	local decal = head:FindFirstChild(decalName)
	if not decal or not decal:IsA("Decal") then
		if decal then decal:Destroy() end
		decal = Instance.new("Decal")
		decal.Name = decalName
		decal.Face = Enum.NormalId.Front
		decal.Texture = ""
		decal.Transparency = 0
		decal.ZIndex = zIndex or 2
		decal.Parent = head
	else
		decal.Face = Enum.NormalId.Front
		decal.ZIndex = zIndex or decal.ZIndex
		decal.Transparency = 0
	end
	return decal
end

local function isCleanDecalMode(head)
	local attr = head:GetAttribute("FaceAnim_SetupMode")
	if attr == "CLEAN_DECAL" then return true end
	if attr == "MOTOR6D" then return false end
	if head:FindFirstChild("RBXEyeDecal") or head:FindFirstChild("RBXMouthDecal") or head:FindFirstChild("RBXFullFaceDecal") then
		return true
	end
	return false
end

local function updateCleanDecalLayer(head, decalName, texUrl)
	local dec = head:FindFirstChild(decalName)
	if not dec or not dec:IsA("Decal") then return end
	local hasTex = (texUrl and texUrl ~= "")
	local nextTex = hasTex and texUrl or ""
	local nextTr = hasTex and 0 or 1
	if dec.Texture ~= nextTex then dec.Texture = nextTex end
	if dec.Transparency ~= nextTr then dec.Transparency = nextTr end
end

function RBXFacePlayer.SetupCharacter(target, setupMode)
	local head = RBXFacePlayer.FindHead(target)
	if not head then
		return nil, "Head not found!"
	end

	local origDecal = head:FindFirstChild("face")
	if not origDecal then
		for _, ch in ipairs(head:GetChildren()) do
			if ch:IsA("Decal") and ch.Name ~= "RBXFullFaceDecal" and ch.Name ~= "RBXEyeDecal" and ch.Name ~= "RBXMouthDecal" then
				origDecal = ch
				break
			end
		end
	end
	if origDecal and not head:GetAttribute("FaceAnim_OrigTexture") then
		head:SetAttribute("FaceAnim_OrigTexture", origDecal.Texture)
	end

	for _, oldName in ipairs({"RBXFacePart", "RBXFaceGui"}) do
		local old = head:FindFirstChild(oldName)
		if old then old:Destroy() end
	end

	local mode = setupMode or head:GetAttribute("FaceAnim_SetupMode")
	if not mode then
		if head:FindFirstChild("EyeMotor") or findLayerPart(head, "RBXEyePart") then
			mode = "MOTOR6D"
		else
			mode = "CLEAN_DECAL"
		end
	end
	head:SetAttribute("FaceAnim_SetupMode", mode)

	if mode == "CLEAN_DECAL" then
		ensureCleanDecalLayer(head, "RBXFullFaceDecal", 2)
		ensureCleanDecalLayer(head, "RBXEyeDecal", 3)
		ensureCleanDecalLayer(head, "RBXMouthDecal", 4)
	else
		ensureMotorDecalLayer(head, "RBXFullFacePart", "FullFaceMotor", 0.015)
		ensureMotorDecalLayer(head, "RBXEyePart", "EyeMotor", 0.018)
		ensureMotorDecalLayer(head, "RBXLeftEyePart", "LeftEyeMotor", 0.019)
		ensureMotorDecalLayer(head, "RBXRightEyePart", "RightEyeMotor", 0.020)
		ensureMotorDecalLayer(head, "RBXPupilPart", "PupilMotor", 0.032)
		ensureMotorDecalLayer(head, "RBXLeftPupilPart", "LeftPupilMotor", 0.0324)
		ensureMotorDecalLayer(head, "RBXRightPupilPart", "RightPupilMotor", 0.0328)
		ensureMotorDecalLayer(head, "RBXMouthPart", "MouthMotor", 0.022)
		ensureMotorDecalLayer(head, "RBXExtraPart", "ExtraMotor", 0.036)
	end

	return head
end

local function ensureExtraLayersFromData(head, data)
	if not head or type(data) ~= "table" then return 0 end
	if head:GetAttribute("FaceAnim_SetupMode") == "CLEAN_DECAL" then return 0 end
	local maxIdx = tonumber(data.extra_layer_count) or 0
	if type(data.extra_layers) == "table" then
		for _, exLyr in ipairs(data.extra_layers) do
			local idx = tonumber(exLyr.index) or 1
			if idx > maxIdx then maxIdx = idx end
		end
	end
	if maxIdx <= 0 and (data.extra_enabled == true) then
		maxIdx = 1
	end
	for i = 1, math.min(maxIdx, 8) do
		local pName = (i == 1) and "RBXExtraPart" or ("RBXExtraPart_" .. i)
		local mName = (i == 1) and "ExtraMotor" or ("ExtraMotor_" .. i)
		ensureMotorDecalLayer(head, pName, mName, 0.036 + (i - 1) * 0.002)
	end
	return maxIdx
end

local function sampleStep(track, t)
	if not track or #track == 0 then return nil end
	local chosen = nil
	for _, kf in ipairs(track) do
		if kf.time_sec <= t + 0.0001 then
			chosen = kf
		else
			break
		end
	end
	return chosen
end

local function sampleTransform(track, t)
	if not track or #track == 0 then
		return 0, 0, 1, 1, 0
	end
	if t <= track[1].time_sec then
		local k = track[1]
		return k.x or 0, k.y or 0, k.sx or 1, k.sy or 1, k.rot or 0
	end
	local last = track[#track]
	if t >= last.time_sec then
		return last.x or 0, last.y or 0, last.sx or 1, last.sy or 1, last.rot or 0
	end
	for i = 1, #track - 1 do
		local a = track[i]
		local b = track[i + 1]
		if t >= a.time_sec and t <= b.time_sec then
			local span = math.max(b.time_sec - a.time_sec, 1e-5)
			local alpha = (t - a.time_sec) / span
			local x = (a.x or 0) + ((b.x or 0) - (a.x or 0)) * alpha
			local y = (a.y or 0) + ((b.y or 0) - (a.y or 0)) * alpha
			local sx = (a.sx or 1) + ((b.sx or 1) - (a.sx or 1)) * alpha
			local sy = (a.sy or 1) + ((b.sy or 1) - (a.sy or 1)) * alpha
			local rot = (a.rot or 0) + ((b.rot or 0) - (a.rot or 0)) * alpha
			return x, y, sx, sy, rot
		end
	end
	return 0, 0, 1, 1, 0
end

local Z_EXTRA_MAP = {
	RBXFullFacePart = 0.015,
	RBXEyePart = 0.018,
	RBXPupilPart = 0.032,
	RBXLeftPupilPart = 0.0324,
	RBXRightPupilPart = 0.0328,
	RBXLeftEyePart = 0.019,
	RBXRightEyePart = 0.020,
	RBXMouthPart = 0.022,
	RBXExtraPart = 0.036,
	RBXExtraPart_2 = 0.038,
	RBXExtraPart_3 = 0.040,
	RBXExtraPart_4 = 0.042,
	RBXExtraPart_5 = 0.044,
	RBXExtraPart_6 = 0.046,
	RBXExtraPart_7 = 0.048,
	RBXExtraPart_8 = 0.050,
}

local function isTransformMoved(x, y, sx, sy, rot)
	return math.abs(x or 0) > 0.005
		or math.abs(y or 0) > 0.005
		or math.abs((sx or 1) - 1) > 0.01
		or math.abs((sy or 1) - 1) > 0.01
		or math.abs(rot or 0) > 0.005
end

function RBXFacePlayer.ApplyAtTime(head, data, t)
	local origDecal = head:FindFirstChild("face")
	local origTex = head:GetAttribute("FaceAnim_OrigTexture") or ""
	if origTex == "" and origDecal and origDecal:IsA("Decal") then
		origTex = origDecal.Texture
	end
	local lim = (data.limit_enabled == true)
	local cleanMode = isCleanDecalMode(head)

	local function setLayer(decalName, partName, motorName, texUrl, x, y, sx, sy, rot)
		if cleanMode then
			if texUrl and texUrl ~= "" and isTransformMoved(x, y, sx, sy, rot) then
				updateCleanDecalLayer(head, decalName, nil)
				if not findLayerPart(head, partName) or not head:FindFirstChild(motorName) then
					ensureMotorDecalLayer(head, partName, motorName, Z_EXTRA_MAP[partName] or 0.006)
				end
				updateMotorDecalLayer(head, partName, motorName, texUrl, x, y, sx, sy, lim, rot)
			else
				updateMotorDecalLayer(head, partName, motorName, nil)
				if texUrl and texUrl ~= "" and not head:FindFirstChild(decalName) then
					ensureCleanDecalLayer(head, decalName, 3)
				end
				updateCleanDecalLayer(head, decalName, texUrl)
			end
		else
			if texUrl and texUrl ~= "" and (not findLayerPart(head, partName) or not head:FindFirstChild(motorName)) then
				ensureMotorDecalLayer(head, partName, motorName, Z_EXTRA_MAP[partName] or 0.0035)
			end
			updateMotorDecalLayer(head, partName, motorName, texUrl, x, y, sx, sy, lim, rot)
		end
	end

	local function clearSplitLayers()
		setLayer("RBXEyeDecal", "RBXEyePart", "EyeMotor", nil)
		setLayer("RBXPupilDecal", "RBXPupilPart", "PupilMotor", nil)
		setLayer("RBXLeftPupilDecal", "RBXLeftPupilPart", "LeftPupilMotor", nil)
		setLayer("RBXRightPupilDecal", "RBXRightPupilPart", "RightPupilMotor", nil)
		setLayer("RBXLeftEyeDecal", "RBXLeftEyePart", "LeftEyeMotor", nil)
		setLayer("RBXRightEyeDecal", "RBXRightEyePart", "RightEyeMotor", nil)
		setLayer("RBXMouthDecal", "RBXMouthPart", "MouthMotor", nil)
	end

	local function applySplitLayers()
		local puActive = (data.mode == "PUPIL_EYE")
		if data.mode == "HYBRID" then
			local swCheck = sampleStep(data.layer_switch_keyframes, t)
			puActive = (swCheck ~= nil) and ((tonumber(swCheck.mode) or 0) == 2)
		elseif data.pupil_enabled == true then
			puActive = true
		end
		if data.mode ~= "PUPIL_EYE" and data.mode ~= "HYBRID" and type(data.pupil_enabled_keyframes) == "table" and #data.pupil_enabled_keyframes > 0 then
			local pek = sampleStep(data.pupil_enabled_keyframes, t)
			puActive = (pek ~= nil) and (pek.enabled == true) or false
		end

		local dual
		if puActive then
			dual = false
		elseif type(data.dual_eyes_keyframes) == "table" and #data.dual_eyes_keyframes > 0 then
			local dek = sampleStep(data.dual_eyes_keyframes, t)
			dual = (dek ~= nil and dek.enabled == true)
		else
			dual = (data.dual_eyes == true)
				or (type(data.left_eye_keyframes) == "table" and #data.left_eye_keyframes > 0)
				or (type(data.right_eye_keyframes) == "table" and #data.right_eye_keyframes > 0)
		end
		local ekf = (not dual) and sampleStep(data.eye_keyframes, t) or nil
		local lkf = dual and sampleStep(data.left_eye_keyframes, t) or nil
		local rkf = dual and sampleStep(data.right_eye_keyframes, t) or nil
		local mkf = sampleStep(data.mouth_keyframes, t)
		local pkf = puActive and sampleStep(data.pupil_keyframes, t) or nil
		local lpkf_s = puActive and sampleStep(data.left_pupil_keyframes, t) or nil
		local rpkf_s = puActive and sampleStep(data.right_pupil_keyframes, t) or nil

		local hasEye = ekf and ekf.roblox_texture_url and ekf.roblox_texture_url ~= ""
		local hasLEye = lkf and lkf.roblox_texture_url and lkf.roblox_texture_url ~= ""
		local hasREye = rkf and rkf.roblox_texture_url and rkf.roblox_texture_url ~= ""
		local hasMouth = mkf and mkf.roblox_texture_url and mkf.roblox_texture_url ~= ""
		local hasAnyPupil = (pkf and pkf.roblox_texture_url and pkf.roblox_texture_url ~= "")
			or (lpkf_s and lpkf_s.roblox_texture_url and lpkf_s.roblox_texture_url ~= "")
			or (rpkf_s and rpkf_s.roblox_texture_url and rpkf_s.roblox_texture_url ~= "")

		if not hasEye and not hasLEye and not hasREye and not hasMouth and not hasAnyPupil then
			clearSplitLayers()
			if origDecal then
				if origTex ~= "" then origDecal.Texture = origTex end
				origDecal.Transparency = 0
			end
		else
			if origDecal then origDecal.Transparency = 1 end
			if dual then
				setLayer("RBXEyeDecal", "RBXEyePart", "EyeMotor", nil)
		setLayer("RBXPupilDecal", "RBXPupilPart", "PupilMotor", nil)
		setLayer("RBXLeftPupilDecal", "RBXLeftPupilPart", "LeftPupilMotor", nil)
		setLayer("RBXRightPupilDecal", "RBXRightPupilPart", "RightPupilMotor", nil)
				if hasLEye then
					local lx, ly, lsx, lsy, lrot = sampleTransform(data.left_eye_transforms, t)
					setLayer("RBXLeftEyeDecal", "RBXLeftEyePart", "LeftEyeMotor", lkf.roblox_texture_url, lx, ly, lsx, lsy, lrot)
					local lpkf = puActive and sampleStep(data.left_pupil_keyframes, t) or nil
					if lpkf and lpkf.roblox_texture_url and lpkf.roblox_texture_url ~= "" then
						local px, py, psx, psy, prot = sampleTransform(data.left_pupil_transforms, t)
						setLayer("RBXLeftPupilDecal", "RBXLeftPupilPart", "LeftPupilMotor", lpkf.roblox_texture_url, lx + px, ly + py, lsx * psx, lsy * psy, lrot + prot)
					else
						setLayer("RBXLeftPupilDecal", "RBXLeftPupilPart", "LeftPupilMotor", nil)
					end
				else
					setLayer("RBXLeftEyeDecal", "RBXLeftEyePart", "LeftEyeMotor", nil)
					setLayer("RBXLeftPupilDecal", "RBXLeftPupilPart", "LeftPupilMotor", nil)
				end
				if hasREye then
					local rx, ry, rsx, rsy, rrot = sampleTransform(data.right_eye_transforms, t)
					setLayer("RBXRightEyeDecal", "RBXRightEyePart", "RightEyeMotor", rkf.roblox_texture_url, rx, ry, rsx, rsy, rrot)
					local rpkf = puActive and sampleStep(data.right_pupil_keyframes, t) or nil
					if rpkf and rpkf.roblox_texture_url and rpkf.roblox_texture_url ~= "" then
						local px, py, psx, psy, prot = sampleTransform(data.right_pupil_transforms, t)
						setLayer("RBXRightPupilDecal", "RBXRightPupilPart", "RightPupilMotor", rpkf.roblox_texture_url, rx + px, ry + py, rsx * psx, rsy * psy, rrot + prot)
					else
						setLayer("RBXRightPupilDecal", "RBXRightPupilPart", "RightPupilMotor", nil)
					end
				else
					setLayer("RBXRightEyeDecal", "RBXRightEyePart", "RightEyeMotor", nil)
					setLayer("RBXRightPupilDecal", "RBXRightPupilPart", "RightPupilMotor", nil)
				end
			else
				setLayer("RBXLeftEyeDecal", "RBXLeftEyePart", "LeftEyeMotor", nil)
				setLayer("RBXRightEyeDecal", "RBXRightEyePart", "RightEyeMotor", nil)
				local ex, ey, esx, esy, erot = sampleTransform(data.eye_transforms, t)
				if hasEye then
					setLayer("RBXEyeDecal", "RBXEyePart", "EyeMotor", ekf.roblox_texture_url, ex, ey, esx, esy, erot)
				else
					setLayer("RBXEyeDecal", "RBXEyePart", "EyeMotor", nil)
				end
				if puActive then
					if pkf and pkf.roblox_texture_url and pkf.roblox_texture_url ~= "" then
						local px, py, psx, psy, prot = sampleTransform(data.pupil_transforms, t)
						setLayer("RBXPupilDecal", "RBXPupilPart", "PupilMotor", pkf.roblox_texture_url, ex + px, ey + py, psx, psy, erot + prot)
					else
						setLayer("RBXPupilDecal", "RBXPupilPart", "PupilMotor", nil)
					end
					if lpkf_s and lpkf_s.roblox_texture_url and lpkf_s.roblox_texture_url ~= "" then
						local px, py, psx, psy, prot = sampleTransform(data.left_pupil_transforms, t)
						setLayer("RBXLeftPupilDecal", "RBXLeftPupilPart", "LeftPupilMotor", lpkf_s.roblox_texture_url, ex + px, ey + py, psx, psy, erot + prot)
					else
						setLayer("RBXLeftPupilDecal", "RBXLeftPupilPart", "LeftPupilMotor", nil)
					end
					if rpkf_s and rpkf_s.roblox_texture_url and rpkf_s.roblox_texture_url ~= "" then
						local px, py, psx, psy, prot = sampleTransform(data.right_pupil_transforms, t)
						setLayer("RBXRightPupilDecal", "RBXRightPupilPart", "RightPupilMotor", rpkf_s.roblox_texture_url, ex + px, ey + py, psx, psy, erot + prot)
					else
						setLayer("RBXRightPupilDecal", "RBXRightPupilPart", "RightPupilMotor", nil)
					end
				else
					setLayer("RBXPupilDecal", "RBXPupilPart", "PupilMotor", nil)
					setLayer("RBXLeftPupilDecal", "RBXLeftPupilPart", "LeftPupilMotor", nil)
					setLayer("RBXRightPupilDecal", "RBXRightPupilPart", "RightPupilMotor", nil)
				end
			end
			if hasMouth then
				local mx, my, msx, msy, mrot = sampleTransform(data.mouth_transforms, t)
				setLayer("RBXMouthDecal", "RBXMouthPart", "MouthMotor", mkf.roblox_texture_url, mx, my, msx, msy, mrot)
			else
				setLayer("RBXMouthDecal", "RBXMouthPart", "MouthMotor", nil)
			end
		end
	end

	if data.mode == "FULL" then
		clearSplitLayers()
		local kf = sampleStep(data.face_keyframes, t)
		local fx, fy, fsx, fsy, frot = sampleTransform(data.face_transforms, t)
		if kf and kf.roblox_texture_url and kf.roblox_texture_url ~= "" then
			if origDecal then origDecal.Transparency = 1 end
			setLayer("RBXFullFaceDecal", "RBXFullFacePart", "FullFaceMotor", kf.roblox_texture_url, fx, fy, fsx, fsy, frot)
		elseif isTransformMoved(fx, fy, fsx, fsy, frot) and origTex ~= "" then
			if origDecal then origDecal.Transparency = 1 end
			setLayer("RBXFullFaceDecal", "RBXFullFacePart", "FullFaceMotor", origTex, fx, fy, fsx, fsy, frot)
		else
			setLayer("RBXFullFaceDecal", "RBXFullFacePart", "FullFaceMotor", nil)
			if origDecal then
				if origTex ~= "" then origDecal.Texture = origTex end
				origDecal.Transparency = 0
			end
		end
	elseif data.mode == "HYBRID" then
		local sw = sampleStep(data.layer_switch_keyframes, t)
		local useSplit
		if sw and sw.mode ~= nil then
			useSplit = (tonumber(sw.mode) or 0) >= 1
		else
			local kfCheck = sampleStep(data.face_keyframes, t)
			useSplit = not (kfCheck and kfCheck.roblox_texture_url and kfCheck.roblox_texture_url ~= "")
		end

		if not useSplit then
			clearSplitLayers()
			local kf = sampleStep(data.face_keyframes, t)
			local fx, fy, fsx, fsy, frot = sampleTransform(data.face_transforms, t)
			if kf and kf.roblox_texture_url and kf.roblox_texture_url ~= "" then
				if origDecal then origDecal.Transparency = 1 end
				setLayer("RBXFullFaceDecal", "RBXFullFacePart", "FullFaceMotor", kf.roblox_texture_url, fx, fy, fsx, fsy, frot)
			elseif isTransformMoved(fx, fy, fsx, fsy, frot) and origTex ~= "" then
				if origDecal then origDecal.Transparency = 1 end
				setLayer("RBXFullFaceDecal", "RBXFullFacePart", "FullFaceMotor", origTex, fx, fy, fsx, fsy, frot)
			else
				setLayer("RBXFullFaceDecal", "RBXFullFacePart", "FullFaceMotor", nil)
				if origDecal then
					if origTex ~= "" then origDecal.Texture = origTex end
					origDecal.Transparency = 0
				end
			end
		else
			setLayer("RBXFullFaceDecal", "RBXFullFacePart", "FullFaceMotor", nil)
			applySplitLayers()
		end
	else
		setLayer("RBXFullFaceDecal", "RBXFullFacePart", "FullFaceMotor", nil)
		applySplitLayers()
	end

	-- Pro Extra / FX Layers (supports 1..N dynamic layers!)
	local exActive = (data.extra_enabled == true)
	if type(data.extra_enabled_keyframes) == "table" and #data.extra_enabled_keyframes > 0 then
		local exk = sampleStep(data.extra_enabled_keyframes, t)
		exActive = (exk ~= nil) and (exk.enabled == true) or false
	end
	if type(data.extra_layers) == "table" and #data.extra_layers > 0 then
		for _, exLyr in ipairs(data.extra_layers) do
			local idx = tonumber(exLyr.index) or 1
			local pName = (idx == 1) and "RBXExtraPart" or ("RBXExtraPart_" .. idx)
			local mName = (idx == 1) and "ExtraMotor" or ("ExtraMotor_" .. idx)
			local dName = (idx == 1) and "RBXExtraDecal" or ("RBXExtraDecal_" .. idx)
			local xkf = exActive and sampleStep(exLyr.keyframes, t) or nil
			if xkf and xkf.roblox_texture_url and xkf.roblox_texture_url ~= "" then
				local xx, xy, xsx, xsy, xrot = sampleTransform(exLyr.transforms, t)
				setLayer(dName, pName, mName, xkf.roblox_texture_url, xx, xy, xsx, xsy, xrot)
			else
				setLayer(dName, pName, mName, nil)
			end
		end
	else
		local xkf = exActive and sampleStep(data.extra_keyframes, t) or nil
		if xkf and xkf.roblox_texture_url and xkf.roblox_texture_url ~= "" then
			local xx, xy, xsx, xsy, xrot = sampleTransform(data.extra_transforms, t)
			setLayer("RBXExtraDecal", "RBXExtraPart", "ExtraMotor", xkf.roblox_texture_url, xx, xy, xsx, xsy, xrot)
		else
			setLayer("RBXExtraDecal", "RBXExtraPart", "ExtraMotor", nil)
		end
	end
end

function RBXFacePlayer.ResetFace(target)
	local head = RBXFacePlayer.FindHead(target)
	if not head then return end
	lastStaticByHead[head] = nil
	for _, dName in ipairs({"RBXFullFaceDecal", "RBXEyeDecal", "RBXLeftEyeDecal", "RBXRightEyeDecal", "RBXMouthDecal"}) do
		updateCleanDecalLayer(head, dName, nil)
	end
	local mesh = head:FindFirstChildOfClass("SpecialMesh")
	local baseW = (mesh and (head.Size.Z * mesh.Scale.X) or head.Size.X) * 0.81
	local baseH = head.Size.Y * ((mesh and mesh.Scale.Y) or 1.0) * 0.81
	for _, pair in ipairs({
		{"RBXFullFacePart", "FullFaceMotor"},
		{"RBXEyePart", "EyeMotor"},
		{"RBXPupilPart", "PupilMotor"},
		{"RBXLeftPupilPart", "LeftPupilMotor"},
		{"RBXRightPupilPart", "RightPupilMotor"},
		{"RBXLeftEyePart", "LeftEyeMotor"},
		{"RBXRightEyePart", "RightEyeMotor"},
		{"RBXMouthPart", "MouthMotor"},
		{"RBXExtraPart", "ExtraMotor"},
		{"RBXExtraPart_2", "ExtraMotor_2"},
		{"RBXExtraPart_3", "ExtraMotor_3"},
		{"RBXExtraPart_4", "ExtraMotor_4"},
		{"RBXExtraPart_5", "ExtraMotor_5"},
		{"RBXExtraPart_6", "ExtraMotor_6"},
		{"RBXExtraPart_7", "ExtraMotor_7"},
		{"RBXExtraPart_8", "ExtraMotor_8"},
	}) do
		updateMotorDecalLayer(head, pair[1], pair[2], nil)
		local fp = findLayerPart(head, pair[1])
		if fp and fp:IsA("BasePart") then
			fp.Size = Vector3.new(baseW, baseH, 0.001)
		end
		local m = head:FindFirstChild(pair[2])
		if m and m:IsA("Motor6D") then
			m.C0 = CFrame.new()
			m.Transform = CFrame.new()
		end
	end
	local origDecal = head:FindFirstChild("face")
	local origTex = head:GetAttribute("FaceAnim_OrigTexture")
	if origDecal then
		if origTex and origTex ~= "" then origDecal.Texture = origTex end
		origDecal.Transparency = 0
	end
end

function RBXFacePlayer.BindTrackMarkers(target, animTrack)
	local head = RBXFacePlayer.SetupCharacter(target)
	if not head or not animTrack then return {} end
	local origDecal = head:FindFirstChild("face")
	local cleanMode = isCleanDecalMode(head)
	local conns = {}
	local map = {
		FaceFull = { decal = "RBXFullFaceDecal", part = "RBXFullFacePart" },
		FaceEye = { decal = "RBXEyeDecal", part = "RBXEyePart" },
		FaceMouth = { decal = "RBXMouthDecal", part = "RBXMouthPart" },
	}
	for markerName, info in pairs(map) do
		table.insert(conns, animTrack:GetMarkerReachedSignal(markerName):Connect(function(texUrl)
			local dec
			if cleanMode then
				dec = head:FindFirstChild(info.decal)
			else
				local fp = findLayerPart(head, info.part)
				dec = fp and fp:FindFirstChildOfClass("Decal")
			end
			if not dec then return end
			if texUrl and texUrl ~= "" then
				if origDecal then origDecal.Transparency = 1 end
				dec.Texture = texUrl
				dec.Transparency = 0
			else
				dec.Texture = ""
				dec.Transparency = 0
			end
		end))
	end
	return conns
end

function RBXFacePlayer.Play(target: Instance, animDataOrJson: any, animTrack: AnimationTrack?, looped: boolean?): CutsceneHandle?
	local head = RBXFacePlayer.SetupCharacter(target)
	if not head then return nil end

	-- Automatically stop any previous face animation running on this same character (prevents overlap/flicker!)
	local prev = activeByHead[head]
	if prev and prev.Stop then
		prev:Stop(true) -- silent stop (skip ResetFace since new anim takes over immediately)
	end

	local data = animDataOrJson
	if typeof(data) == "string" then
		data = HttpService:JSONDecode(data)
	end
	ensureExtraLayersFromData(head, data)
	task.spawn(RBXFacePlayer.Preload, data)

	local duration = math.max(tonumber(data.duration_sec) or 2.0, 0.01)
	local startClock = os.clock()
	local stopped = false
	local paused = false
	local pausedAt = 0
	local lastTime = 0
	local finishedNormally = false
	local completedSig = createSignal()
	local conn
	local trackStoppedConn

	local handle: any = {
		Track = animTrack,
		Duration = duration,
		Completed = completedSig,
	}

	local function finish(silent, normal)
		if stopped then return end
		stopped = true
		paused = false
		finishedNormally = (normal == true)
		if conn then conn:Disconnect(); conn = nil end
		if trackStoppedConn then trackStoppedConn:Disconnect(); trackStoppedConn = nil end
		if activeByHead[head] == handle then
			activeByHead[head] = nil
		end
		if not silent and head and head.Parent then
			restoreIdleOrReset(head)
		end
		completedSig:_fire(finishedNormally)
	end

	function handle:IsPlaying(): boolean
		return (not stopped) and (not paused)
	end

	function handle:Pause()
		if stopped or paused then return end
		paused = true
		pausedAt = animTrack and animTrack.TimePosition or (os.clock() - startClock)
		lastTime = pausedAt
	end

	function handle:Resume()
		if stopped or not paused then return end
		paused = false
		startClock = os.clock() - pausedAt
	end

	function handle:Wait(): boolean
		if stopped then return finishedNormally end
		return completedSig:Wait()
	end

	function handle.Stop(selfOrSilent, silentArg)
		local silent = (selfOrSilent == handle) and (silentArg == true) or (selfOrSilent == true)
		finish(silent, false)
	end

	activeByHead[head] = handle

	if animTrack and not looped then
		trackStoppedConn = animTrack.Stopped:Connect(function()
			finish(false, true)
		end)
	end

	-- Apply frame 0 immediately so there is zero 1-frame delay
	RBXFacePlayer.ApplyAtTime(head, data, 0)

	conn = RunService.Heartbeat:Connect(function()
		if stopped or not head.Parent then
			finish(true, false)
			return
		end
		if paused then
			return
		end
		local t
		if animTrack then
			if not animTrack.IsPlaying then
				return
			end
			t = animTrack.TimePosition
		else
			t = os.clock() - startClock
			if t > duration then
				if looped then
					startClock = os.clock()
					t = 0
				else
					RBXFacePlayer.ApplyAtTime(head, data, duration)
					finish(false, true)
					return
				end
			end
		end
		lastTime = t
		RBXFacePlayer.ApplyAtTime(head, data, t)
	end)

	return handle
end

-- One-line Cutscene / Synced Playback helper (works with BOTH ModuleScript JSON and Merged KeyframeSequence Markers!)
-- Usage:
--   local cs = RBXFacePlayer.PlayCutscene(rig, "rbxassetid://123456", require(game.ReplicatedStorage.RBXFaceAnims.FaceAnim_xxx), false)
--   cs:Wait()
--   -- OR if using a merged KeyframeSequence (Motor6D + KeyframeMarkers), omit faceData:
--   local cs = RBXFacePlayer.PlayCutscene(rig, "rbxassetid://123456", nil, false)
function RBXFacePlayer.PlayCutscene(character: Instance, animOrTrack: any, faceDataOrJson: any, looped: boolean?): CutsceneHandle?
	local head = RBXFacePlayer.SetupCharacter(character)
	if not head then return nil end

	local track: AnimationTrack? = nil
	if typeof(animOrTrack) == "Instance" and animOrTrack:IsA("AnimationTrack") then
		track = animOrTrack
	elseif animOrTrack ~= nil then
		local hum = character:FindFirstChildOfClass("Humanoid") or character:FindFirstChildOfClass("AnimationController")
		local animator = hum and (hum:FindFirstChildOfClass("Animator") or Instance.new("Animator", hum))
		if animator then
			local animObj
			if typeof(animOrTrack) == "Instance" and animOrTrack:IsA("Animation") then
				animObj = animOrTrack
			else
				animObj = Instance.new("Animation")
				animObj.AnimationId = tostring(animOrTrack)
			end
			track = animator:LoadAnimation(animObj)
			if looped ~= nil then track.Looped = looped end
			track:Play()
		end
	end

	local faceHandle = nil
	local markerConns = {}
	if faceDataOrJson ~= nil then
		faceHandle = RBXFacePlayer.Play(character, faceDataOrJson, track, looped)
	elseif track ~= nil then
		markerConns = RBXFacePlayer.BindTrackMarkers(character, track)
	end

	local faceDur = (faceHandle and faceHandle.Duration) or 0
	local trackDur = (track and track.Length and track.Length > 0) and track.Length or 0
	local duration = math.max(faceDur, trackDur)

	local stopped = false
	local paused = false
	local savedSpeed = 1
	local finishedNormally = false
	local completedSig = createSignal()
	local endConn = nil

	local handle: any = {
		Track = track,
		FaceHandle = faceHandle,
		Duration = duration,
		Completed = completedSig,
	}

	local function disconnectMarkers()
		for _, c in ipairs(markerConns) do
			if c and c.Disconnect then c:Disconnect() end
		end
		table.clear(markerConns)
	end

	local function finalize(silent, normal, fromFaceEnd)
		if stopped then return end
		stopped = true
		paused = false
		finishedNormally = (normal == true)
		if endConn then
			if endConn.Disconnect then endConn:Disconnect() end
			endConn = nil
		end
		if track and track.IsPlaying then
			track:Stop()
		end
		if faceHandle and not fromFaceEnd then
			faceHandle:Stop(true)
		end
		disconnectMarkers()
		if not silent and not fromFaceEnd then
			restoreIdleOrReset(head)
		end
		completedSig:_fire(finishedNormally)
	end

	function handle:IsPlaying(): boolean
		return (not stopped) and (not paused)
	end

	function handle:Pause()
		if stopped or paused then return end
		paused = true
		if track then
			savedSpeed = (track.Speed ~= 0) and track.Speed or 1
			track:AdjustSpeed(0)
		end
		if faceHandle then
			faceHandle:Pause()
		end
	end

	function handle:Resume()
		if stopped or not paused then return end
		paused = false
		if track then
			track:AdjustSpeed(savedSpeed)
		end
		if faceHandle then
			faceHandle:Resume()
		end
	end

	function handle:Wait(): boolean
		if stopped then return finishedNormally end
		return completedSig:Wait()
	end

	function handle.Stop(selfOrSilent, silentArg)
		local silent = (selfOrSilent == handle) and (silentArg == true) or (selfOrSilent == true)
		finalize(silent, false, false)
	end

	if faceHandle and faceHandle.Completed then
		endConn = faceHandle.Completed:Once(function(normal)
			finalize(false, normal, true)
		end)
	elseif track and not looped then
		endConn = track.Stopped:Once(function()
			finalize(false, true, false)
		end)
	elseif not faceHandle and not track then
		stopped = true
		finishedNormally = true
	end

	return handle
end

-- Find a Cutscene Pack Folder under ReplicatedStorage.RBXCutscenes by name (or pass Folder directly)
function RBXFacePlayer.GetPack(packNameOrFolder: string | Instance): Folder?
	if typeof(packNameOrFolder) == "Instance" and packNameOrFolder:IsA("Folder") then
		return packNameOrFolder
	end
	local root = ReplicatedStorage:FindFirstChild("RBXCutscenes")
	if not root then return nil end
	local pack = root:FindFirstChild(tostring(packNameOrFolder))
	return (pack and pack:IsA("Folder")) and pack or nil
end

-- Preload a Cutscene Pack by name (or Folder) before playing
function RBXFacePlayer.PreloadPack(packNameOrFolder: string | Instance): number
	local pack = RBXFacePlayer.GetPack(packNameOrFolder)
	if not pack then return 0 end
	local playMod = pack:FindFirstChild("Play")
	if playMod and playMod:IsA("ModuleScript") then
		local ok, cs = pcall(require, playMod)
		if ok and type(cs) == "table" and type(cs.Preload) == "function" then
			return cs.Preload()
		end
	end
	local faceMod = pack:FindFirstChild("FaceData")
	local faceAssets = pack:FindFirstChild("FaceAssets")
	if faceMod and faceMod:IsA("ModuleScript") then
		local ok, fd = pcall(require, faceMod)
		if ok and fd then
			return RBXFacePlayer.Preload(fd, faceAssets)
		end
	end
	return 0
end

-- 1-line helper: Play any Cutscene Pack under ReplicatedStorage.RBXCutscenes by name (or Folder)!
function RBXFacePlayer.PlayPack(character: Instance, packNameOrFolder: string | Instance, looped: boolean?): CutsceneHandle?
	local pack = RBXFacePlayer.GetPack(packNameOrFolder)
	if not pack then
		warn("[RBXFacePlayer] Cutscene pack not found: " .. tostring(packNameOrFolder))
		return nil
	end
	local playMod = pack:FindFirstChild("Play")
	if not playMod or not playMod:IsA("ModuleScript") then
		warn("[RBXFacePlayer] Pack missing Play ModuleScript: " .. pack:GetFullName())
		return nil
	end
	local ok, cs = pcall(require, playMod)
	if not ok or type(cs) ~= "table" or type(cs.Start) ~= "function" then
		warn("[RBXFacePlayer] Failed to load Cutscene Play module: " .. pack:GetFullName())
		return nil
	end
	return cs.Start(character, looped == true)
end

-- ============================================================================
-- SCRIPTER / AI RUNTIME API: Static Expression, Reactions (Damage) & Idle Loop
-- ============================================================================

local function normalizeAssetUrl(v)
	if v == nil or v == "" then return nil end
	local s = tostring(v)
	if s:match("^%d+$") then
		return "rbxassetid://" .. s
	end
	return s
end

local function makeSingleTransformTrack(tr)
	if type(tr) ~= "table" then return nil end
	return {{
		time_sec = 0,
		x = tonumber(tr.x) or 0,
		y = tonumber(tr.y) or 0,
		sx = tonumber(tr.sx) or 1,
		sy = tonumber(tr.sy) or 1,
		rot = tonumber(tr.rot) or 0,
	}}
end

local function extractFirstUrl(track)
	if type(track) ~= "table" then return nil end
	for _, kf in ipairs(track) do
		if kf and type(kf.roblox_texture_url) == "string" and kf.roblox_texture_url ~= "" then
			return kf.roblox_texture_url
		end
	end
	return nil
end

local function extractFirstTransform(track)
	if type(track) ~= "table" or #track == 0 then return nil end
	local k = track[1]
	if type(k) ~= "table" then return nil end
	return {
		x = tonumber(k.x) or 0,
		y = tonumber(k.y) or 0,
		sx = tonumber(k.sx) or 1,
		sy = tonumber(k.sy) or 1,
		rot = tonumber(k.rot) or 0,
	}
end

local function resolveFaceDataSource(src)
	if typeof(src) == "Instance" then
		local mod = src:IsA("ModuleScript") and src or src:FindFirstChild("FaceData")
		if mod and mod:IsA("ModuleScript") then
			local ok, res = pcall(require, mod)
			if ok and type(res) == "table" then return res end
			if ok and type(res) == "string" then
				local okD, dec = pcall(function() return HttpService:JSONDecode(res) end)
				if okD and type(dec) == "table" then return dec end
			end
		end
		return nil
	elseif type(src) == "string" then
		local okD, dec = pcall(function() return HttpService:JSONDecode(src) end)
		if okD and type(dec) == "table" then return dec end
		return nil
	elseif type(src) == "table" then
		return src
	end
	return nil
end

local function isFaceDataTable(tbl)
	return type(tbl) == "table" and (
		tbl.schema ~= nil
		or tbl.eye_keyframes ~= nil
		or tbl.mouth_keyframes ~= nil
		or tbl.face_keyframes ~= nil
		or tbl.pupil_keyframes ~= nil
	)
end

applyStaticExpressionInternal = function(target: Instance, expr: ExpressionConfig)
	local head = RBXFacePlayer.SetupCharacter(target)
	if not head or type(expr) ~= "table" then return nil end
	local faceUrl = normalizeAssetUrl(expr.face)
	local eyeUrl = normalizeAssetUrl(expr.eye)
	local mouthUrl = normalizeAssetUrl(expr.mouth)
	local pupilUrl = normalizeAssetUrl(expr.pupil)
	local extraUrl = normalizeAssetUrl(expr.extra)

	local fakeData = {
		mode = faceUrl and "FULL" or (pupilUrl and "PUPIL_EYE" or "SPLIT"),
		limit_enabled = false,
		duration_sec = 0.1,
		face_keyframes = faceUrl and {{ time_sec = 0, roblox_texture_url = faceUrl }} or {},
		face_transforms = makeSingleTransformTrack(expr.faceOffset or expr.faceTransform),
		eye_keyframes = eyeUrl and {{ time_sec = 0, roblox_texture_url = eyeUrl }} or {},
		eye_transforms = makeSingleTransformTrack(expr.eyeOffset or expr.eyeTransform),
		pupil_keyframes = pupilUrl and {{ time_sec = 0, roblox_texture_url = pupilUrl }} or {},
		pupil_transforms = makeSingleTransformTrack(expr.pupilOffset or expr.pupilTransform),
		mouth_keyframes = mouthUrl and {{ time_sec = 0, roblox_texture_url = mouthUrl }} or {},
		mouth_transforms = makeSingleTransformTrack(expr.mouthOffset or expr.mouthTransform),
		extra_enabled = (extraUrl ~= nil),
		extra_keyframes = extraUrl and {{ time_sec = 0, roblox_texture_url = extraUrl }} or {},
		extra_transforms = makeSingleTransformTrack(expr.extraOffset or expr.extraTransform),
	}
	RBXFacePlayer.ApplyAtTime(head, fakeData, 0)
	return head
end

-- Set a static expression immediately (remembered as fallback if TriggerReaction/Play ends while Idle is off; cleared by ResetFace):
--   { face = id, eye = id, mouth = id, pupil = id, extra = id,
--     eyeOffset = { x=0, y=0, sx=1, sy=1, rot=0 }, mouthOffset = { ... } }
function RBXFacePlayer.SetStaticExpression(target: Instance, expr: ExpressionConfig)
	local head = applyStaticExpressionInternal(target, expr)
	if head and type(expr) == "table" then
		lastStaticByHead[head] = table.clone(expr)
	end
	return head
end

-- Temporarily trigger a reaction face (e.g. hurt / hit / surprised) for durationSec, then restore idle, last static expression, or original face.
function RBXFacePlayer.TriggerReaction(target: Instance, expr: ExpressionConfig, durationSec: number?)
	local head = RBXFacePlayer.SetupCharacter(target)
	if not head or type(expr) ~= "table" then return nil end
	local dur = math.max(0.05, tonumber(durationSec) or 0.6)
	local token = (activeReactionTokenByHead[head] or 0) + 1
	activeReactionTokenByHead[head] = token

	applyStaticExpressionInternal(head, expr)
	task.delay(dur, function()
		if activeReactionTokenByHead[head] ~= token then return end
		activeReactionTokenByHead[head] = nil
		if activeByHead[head] then return end
		restoreIdleOrReset(head)
	end)
	return token
end

-- 1-line helper: automatically show hurtExpr whenever Humanoid takes damage!
function RBXFacePlayer.BindHealthReaction(character: Instance, hurtExpr: ExpressionConfig, durationSec: number?, minDamage: number?)
	if not character then return nil end
	local hum = character:FindFirstChildOfClass("Humanoid")
	if not hum then return nil end
	local lastHealth = hum.Health
	local threshold = tonumber(minDamage) or 1
	return hum.HealthChanged:Connect(function(newHealth)
		if newHealth < lastHealth - threshold + 0.001 then
			RBXFacePlayer.TriggerReaction(character, hurtExpr, durationSec or 0.6)
		end
		lastHealth = newHealth
	end)
end

-- Lightweight runtime Idle Face Loop (random blinks, custom eye sequence, optional transforms & FaceData auto-import).
-- Automatically pauses while RBXFacePlayer.Play() or TriggerReaction() is active and resumes automatically after!
function RBXFacePlayer.StartIdle(target: Instance, configOrFaceData: (IdleConfig | any)?): IdleHandle?
	local head = RBXFacePlayer.SetupCharacter(target)
	if not head then return nil end
	if activeIdleByHead[head] and activeIdleByHead[head].Stop then
		activeIdleByHead[head]:Stop()
	end

	local config: any
	if typeof(configOrFaceData) == "Instance" or isFaceDataTable(configOrFaceData) then
		config = { faceData = configOrFaceData }
	else
		config = type(configOrFaceData) == "table" and configOrFaceData or {}
	end

	local fd = config.faceData and resolveFaceDataSource(config.faceData) or nil
	local curEye = normalizeAssetUrl(config.defaultEye or config.eye or (fd and extractFirstUrl(fd.eye_keyframes)))
	local curMouth = normalizeAssetUrl(config.defaultMouth or config.mouth or (fd and extractFirstUrl(fd.mouth_keyframes)))
	local curPupil = normalizeAssetUrl(config.defaultPupil or config.pupil or (fd and extractFirstUrl(fd.pupil_keyframes)))
	local curFace = normalizeAssetUrl(config.defaultFace or config.face or ((not curEye and not curMouth) and fd and extractFirstUrl(fd.face_keyframes) or nil))
	local faceOffset = config.faceOffset or config.faceTransform or (fd and extractFirstTransform(fd.face_transforms))
	local eyeOffset = config.eyeOffset or config.eyeTransform or (fd and extractFirstTransform(fd.eye_transforms))
	local mouthOffset = config.mouthOffset or config.mouthTransform or (fd and extractFirstTransform(fd.mouth_transforms))
	local pupilOffset = config.pupilOffset or config.pupilTransform or (fd and extractFirstTransform(fd.pupil_transforms))

	local stopped = false
	local paused = false
	local blinkEye = normalizeAssetUrl(config.blinkEye)
	local blinkMin = tonumber(config.blinkIntervalMin) or 2.2
	local blinkMax = tonumber(config.blinkIntervalMax) or 4.5
	local blinkDur = tonumber(config.blinkDuration) or 0.12

	local handle: any = {}
	function handle._applyCurrent()
		if stopped or paused or activeByHead[head] or activeReactionTokenByHead[head] then return end
		if curFace or curEye or curMouth or curPupil then
			applyStaticExpressionInternal(head, {
				face = curFace,
				eye = curEye,
				mouth = curMouth,
				pupil = curPupil,
				faceOffset = faceOffset,
				eyeOffset = eyeOffset,
				mouthOffset = mouthOffset,
				pupilOffset = pupilOffset,
			})
		end
	end
	function handle:Pause() paused = true end
	function handle:Resume() paused = false; handle._applyCurrent() end
	function handle:Stop()
		if stopped then return end
		stopped = true
		if activeIdleByHead[head] == handle then activeIdleByHead[head] = nil end
		if not activeByHead[head] and not activeReactionTokenByHead[head] then
			RBXFacePlayer.ResetFace(head)
		end
	end

	activeIdleByHead[head] = handle
	handle._applyCurrent()

	-- Optional random blinking loop
	if blinkEye then
		task.spawn(function()
			while not stopped and head.Parent do
				local waitT = blinkMin + math.random() * math.max(0.1, blinkMax - blinkMin)
				task.wait(waitT)
				if stopped or not head.Parent then break end
				if not paused and not activeByHead[head] and not activeReactionTokenByHead[head] then
					applyStaticExpressionInternal(head, {
						eye = blinkEye,
						mouth = curMouth,
						eyeOffset = eyeOffset,
						mouthOffset = mouthOffset,
					})
					task.wait(blinkDur)
					if not stopped and head.Parent then
						handle._applyCurrent()
					end
				end
			end
		end)
	end

	-- Optional custom Eye sequence loop: eyeSequence = {{url=..., hold=0.8}, ...}, eyeOrder = {1, 3, 2}
	if type(config.eyeSequence) == "table" and #config.eyeSequence > 0 then
		task.spawn(function()
			local seq = config.eyeSequence
			local ord = (type(config.eyeOrder) == "table" and #config.eyeOrder > 0) and config.eyeOrder or nil
			local idx = 1
			while not stopped and head.Parent do
				local stepIdx = ord and ord[idx] or idx
				local st = seq[stepIdx] or seq[1]
				if st then
					curEye = normalizeAssetUrl(st.url or st.id or st[1])
					handle._applyCurrent()
					task.wait(math.max(0.05, tonumber(st.hold or st[2]) or 0.6))
				else
					task.wait(0.5)
				end
				idx += 1
				if idx > (ord and #ord or #seq) then idx = 1 end
			end
		end)
	end

	return handle
end

return RBXFacePlayer
]]

-- ============================================================================
-- LOCALIZATION (TR / EN)
-- ============================================================================
local currentLang = plugin:GetSetting("RBXFaceLang") or "TR"
if currentLang ~= "TR" and currentLang ~= "EN" then currentLang = "TR" end

local LANG = {
	TR = {
		tab_anim = "Yüz Animasyonu",
		tab_export = "PNG Export",
		sec_setup = "1 · RIG KURULUMU",
		sec_json = "2 · BLENDER JSON & YÜZ ÖNİZLEME",
		sec_merge = "3 · GÖVDE + YÜZ ÖNİZLE & CUTSCENE",
		sec_eclipse = "ECLIPSE ANIMATOR (GÖVDE + YÜZ)",
		sec_apex = "APEX ANIMATOR (GÖVDE + YÜZ)",
		sec_phase = "PHASE ANIMATOR (GÖVDE + YÜZ)",
		sec_styl = "STYL ANIMATOR (GÖVDE + YÜZ)",
		sec_moon = "MOON ANIMATOR 2 (GÖVDE + YÜZ)",
		sec_export = "GELİŞMİŞ · DİĞER DIŞA AKTARIMLAR",
		cutscene_name_ph = "Cutscene adı (örn: Intro_Sahne1) — boş bırakırsan otomatik",
		eclipse_none = "Eclipse Save: (ServerStorage'da kayıt bulunamadı)",
		eclipse_sel = "Eclipse Save: %s (%d/%d)",
		btn_eclipse_bind = "📥 Eclipse'ten Gövde Animasyonu Bağla",
		btn_eclipse_inject = "☀ Seçili Eclipse Dosyasına Yüz Aktar",
		eclipse_hint = "İpucu: Eclipse'te projeni kaydet, sonra buradan yüzü direkt FaceKeys'e aktar veya gövdeyi bağla!",
		ok_eclipse_bind = "Eclipse'ten bağlandı: %s → %s (%d kare)",
		ok_eclipse_inject = "Eclipse'e aktarıldı: %s / %s (%d kare) · Eclipse'te projeyi tekrar aç!",
		err_eclipse_none = "Eclipse Animator kaydı bulunamadı! Önce Eclipse'te projeyi kaydet.",
		err_eclipse_norig = "Bu Eclipse kaydında uygun Rig (Model) bulunamadı!",
		apex_none = "Apex Save: (Rig içi __ApexAnimatorSaves bulunamadı)",
		apex_sel = "Apex Save: %s / %s (%d/%d)",
		btn_apex_inject = "⚡ Seçili Apex Dosyasına Yüz Aktar",
		apex_hint = "İpucu: Apex Animator'da projeni kaydet (Rig içi __ApexAnimatorSaves), sonra yüzü aktar ve Apex'te projeyi tekrar aç!",
		ok_apex_inject = "Apex'e aktarıldı: %s / %s (%d kare) · Apex'te projeyi tekrar aç!",
		err_apex_none = "Apex Animator kaydı bulunamadı! Önce Apex Animator'da projeyi kaydet.",
		err_apex_decode = "Apex save verisi okunamadı/çözülemedi: %s",
		phase_none = "Phase Save: (ServerStorage.PhaseAnimatorSaves bulunamadı)",
		phase_sel = "Phase Save: %s (%d/%d)",
		btn_phase_inject = "◈ Seçili Phase Dosyasına Yüz Aktar",
		btn_phase_bake = "🎬 Phase Save'den Cutscene Pack Oluştur (Oyun İçi)",
		phase_hint = "İpucu: Phase Animator'da projeni kaydet, sonra yüzü aktar! Oyun içi oynatma için yukarıdaki 'Cutscene Pack Oluştur' butonunu kullan.",
		ok_phase_inject = "Phase'e aktarıldı: %s / %s (%d kare) · Phase'de projeyi tekrar aç!",
		err_phase_none = "Phase Animator kaydı bulunamadı! Önce Phase Animator'da projeyi kaydet.",
		err_phase_decode = "Phase save verisi okunamadı/çözülemedi: %s",
		styl_none = "Styl Save: (ServerStorage.StylAnimator bulunamadı)",
		styl_sel = "Styl Save: %s (%d/%d)",
		btn_styl_inject = "★ Seçili Styl Dosyasına Yüz Aktar",
		styl_hint = "İpucu: Styl Animator'da projeni kaydet (ServerStorage.StylAnimator > Rig Animations), sonra yüzü aktar ve Styl'da projeyi tekrar aç!",
		ok_styl_inject = "Styl'a aktarıldı: %s / %s (%d kare) · Styl'da projeyi tekrar aç!",
		err_styl_none = "Styl Animator kaydı bulunamadı! Önce Styl Animator'da projeyi kaydet.",
		err_styl_decode = "Styl save verisi okunamadı/çözülemedi: %s",
		lb_idle = "🔌 Blender Live Bridge · Hazır",
		lb_btn_check = "🔌 Kontrol Et",
		lb_btn_pull_face = "⚡ Blender'dan Face Çek",
		lb_btn_pull_both = "🔥 Body + Face Çek (RBXMonkey)",
		lb_ok_health = "🟢 Bağlı: %s (%.0f FPS · F%d–F%d) · RBXMonkey %s",
		lb_ok_pull = "Blender'dan Face çekildi: %s (%.0f FPS · %d byte) · Hazır!",
		lb_ok_pull_both = "Body + Face çekildi: %s (%d body KF · %.2fs) · Enjekte veya Önizlemeye Hazır!",
		lb_body_inject_off = "☐ Enjekte: Sadece Face (Body + Face için tıkla)",
		lb_body_inject_on = "☑ Enjekte: Body + Face (Eclipse / Apex / Phase / Styl / Moon)",
		lb_err_conn = "Blender Live Bridge'e bağlanılamadı — Blender Export sekmesinden başlatın!",
		anim_hint = "Explorer'da R6/R15 Rig'i seç ve kurulum modunu belirle:",
		mode_clean = "✨ Temiz Decal",
		mode_motor = "⚙ Motor6D",
		mode_clean_desc = "Sabit kafa Decal katmanları (ekstra parça yok, hızlı ifade değişimi).",
		mode_motor_desc = "Önerilen: Kaydırma, 2D döndürme, ölçekleme, çift göz ve Eclipse uyumlu.",
		btn_setup = "Rig'e Yüz Sistemini Kur",
		btn_clear_json = "X Temizle",
		btn_reset_rig = "↺ Rig & Yüz Sıfırla",
		ok_reset_rig = "Rig & Yüz sıfırlandı (tüm Motor6D ve yüz katmanları başlangıç pozuna döndü).",
		err_rig_not_setup = "⚠ Yüz rigi kurulmamış! Önce 'Rig'e Yüz Sistemini Kur' butonuna bas.",
		err_rig_missing_eye = "⚠ Göz (Eye) rigi bulunamadı! Lütfen 'Rig'e Yüz Sistemini Kur' ile tekrar kur.",
		err_rig_missing_mouth = "⚠ Ağız (Mouth) rigi bulunamadı! Lütfen 'Rig'e Yüz Sistemini Kur' ile tekrar kur.",
		err_rig_missing_face = "⚠ Full Face rigi bulunamadı! Lütfen 'Rig'e Yüz Sistemini Kur' ile tekrar kur.",
		err_rig_need_motor = "⚠ Çift Göz (Left/Right Eye) için '⚙ Motor6D' modunda tekrar rig kurun!",
		sec_saved_packs = "KAYITLI CUTSCENE PAKETLERİ (TIKLA & ÖNİZLE)",
		playing_pack = "Cutscene Paketi Oynatılıyor · %s",
		pill_rig_none = "● Rig: Seçilmedi",
		pill_rig_ready = "✓ Rig: %s (%s)",
		pill_rig_unsetup = "◐ Rig: %s (Kurulmadı)",
		pill_json_none = "● JSON: Boş",
		pill_json_ok = "✓ JSON: %.2fs · %g FPS · %dF",
		pill_json_file = "✓ JSON: Dosya Yüklü",
		pill_json_err = "⚠ JSON: Geçersiz",
		fps_mm_title = "⚠ FPS Uyuşmazlığı Algılandı",
		fps_mm_body = "Mevcut animasyon: %g FPS\n%s (%s): %g FPS\n\nBlender Live Bridge ile sahneni bozmadan %g FPS olarak yeniden çekip otomatik enjekte edebilirsin.",
		fps_mm_repull = "⚡ %g FPS Re-Pull & Enjekte Et (Blender)",
		fps_mm_asis = "▶ Olduğu Gibi Enjekte Et (%g FPS)",
		fps_mm_cancel = "X İptal",
		fps_mm_pulling = "⏳ Blender'dan %g FPS yeniden çekiliyor...",
		pill_body_auto = "○ Gövde: Otomatik",
		pill_body_ok = "✓ Gövde: %s",
		moon_hint = "İpucu: Moon Animator 2'de projeni kaydet, sonra aktar! (Not: Moon 'Export Rigs' oyun içi yüz desteklemez — oyun içi için Cutscene Pack kullan!)",
		moon_none = "Moon Save: (ServerStorage.MoonAnimator2Saves bulunamadı)",
		moon_sel = "Moon Save: %s (%d/%d)",
		btn_moon_refresh = "Yenile",
		btn_moon_next = "Değiştir ›",
		btn_moon_new = "+ Yeni",
		ch_face = "Yüz",
		ch_eye = "Göz",
		ch_mouth = "Ağız",
		ch_hide_orig = "Orijinal Gizle",
		btn_moon_inject = "🌙 Seçili Moon Dosyasına Aktar",
		btn_moon_save_bake = "🎬 Moon Save'den Cutscene Pack Oluştur (Oyun İçi)",
		btn_moon_bake = "🎬 Cutscene Paketi Oluştur (Tek Klasör)",
		btn_adv_closed = "▸ Eclipse / Apex / Phase / Styl / Moon & Gelişmiş",
		btn_adv_open = "▾ Eclipse / Apex / Phase / Styl / Moon & Gelişmiş",
		ok_moon_new = "Yeni Moon Save oluşturuldu: %s",
		ok_moon_inject = "Moon'a aktarıldı: %s (%d kanal, %d kare) · Moon'da dosyayı tekrar aç!",
		ok_moon_bake = "Cutscene Paketi hazır: ReplicatedStorage.RBXCutscenes.%s (%d yüz karesi%s)",
		err_moon_none = "Önce Moon Animator 2'de 'Rig Animation' tikini kaldır → 'New Moon 2 File' → File > Save yap!",
		err_moon_no_face = "Kaydedilecek yüz verisi yok! Önce Blender JSON yapıştır veya .json yükle.",
		ok_setup_clean = "Kuruldu (Temiz Kafa Decal): %s · Cutscene hazır!",
		ok_setup_motor = "Kuruldu (Hareketli Motor6D): %s · Eclipse / rbxmonkey / Cutscene hazır!",
		json_ph = "Blender'dan 'Studio'ya Kopyala' yap, buraya Ctrl+V ile yapıştır...",
		btn_play = "▶  Yüz Önizle",
		btn_stop = "⏹  Durdur",
		merge_hint = "Explorer'da rbxmonkey KeyframeSequence'ini seç -> Bağla -> Gövde + Yüzü birlikte önizle veya birleştir!",
		kfs_none = "Bağlı Gövde KFS: (Seçilmedi — AnimSaves'ten otomatik aranır)",
		kfs_bound = "Bağlı Gövde KFS: %s (%d kare)",
		btn_bind_kfs = "📌 Seçili Gövde KeyframeSequence'i Bağla",
		btn_play_both = "▶  Birlikte Önizle (Gövde+Yüz)",
		btn_merge_kfs = "🔗 Birleştir (Gövde KFS + Yüz -> Yeni KFS)",
		btn_save_mod = "ModuleScript Kaydet (RBXFaceAnims)",
		btn_save_kfs = "Sadece Yüz KeyframeSequence Oluştur",
		btn_make_script = "📜 Oyun İçi Cutscene Scripti Oluştur",
		ready = "Hazır — Rig veya rbxmonkey KeyframeSequence seç.",
		err_no_head = "Seçili objede 'Head' bulunamadı! R6/R15 Rig'i seç.",
		err_no_kfs = "Explorer'da bir KeyframeSequence seç (veya Rig.AnimSaves içinde olmalı)!",
		ok_setup = "Kuruldu: %s (Motor6D + Decal · Eclipse/rbxmonkey hazır)",
		ok_bound_kfs = "Bağlandı: %s (%d kare) — Şimdi Birlikte Önizle veya Birleştir!",
		stopped = "Önizleme durduruldu, rig başlangıç pozisyonuna döndü.",
		err_json = "Geçerli Blender JSON verisi yapıştır (veya RBXFaceAnims'te kayıtlı anim olsun)!",
		playing = "Yüz Oynatılıyor · %s · Sınır:%s · %.2fs",
		playing_both = "Birlikte Oynatılıyor · %s + Yüz · %.2fs",
		preloading = "Yüz görselleri önbelleğe alınıyor (%d Decal)...",
		preload_progress = "Yüzler yükleniyor... %d / %d",
		preload_hint = "Hemen oynatmak için Preview'a tekrar tıkla",
		preload_partial_warn = "⚠ %d yüz yüklenemedi (%s) — Önizleme devam ediyor",
		preload_skipped = "Ön yükleme atlandı — Hemen oynatılıyor",
		btn_load_json = "📂 .json",
		json_loaded_file = "JSON yüklendi: %s (%.1f KB · %.2fs · %d kare)",
		scrub_paused = "Duraklatıldı · %.2fs / %.2fs (Kare %d)",
		saved_mod = "Kaydedildi: ReplicatedStorage.RBXFaceAnims.%s",
		saved_kfs = "KeyframeSequence hazır (%d kare): %s (Eclipse/rbxmonkey!)",
		merged_kfs = "Birleştirildi (%d kare): %s (Gövde + Yüz Motor6D + Decal Marker!)",
		made_script = "Hazır Cutscene Scripti oluşturuldu: %s",
		sec_png = "FACEPACK PNG EXPORT (YAN ÖZELLİK)",
		exp_hint = "Explorer'da Part -> Decal içeren Facepack seç ve şeffaf PNG indir.",
		btn_scan = "Seçili Decalleri Tara",
		btn_export = "PC'ye Şeffaf PNG İndir (Bridge)",
		exp_ph = "-- Taranan Decaller burada görünür --",
		exp_none = "Explorer'da hiçbir şey seçili değil!",
		exp_found = "Bulundu: %d adet Decal!",
		exp_ok = "Başarılı! %s",
		exp_nobridge = "Bridge kapalı! Blender > Kanır Face > Export > '🚀 PNG Bridge Başlat' butonuna bas.",
		bridge_online = "✓ Bridge: Bağlı (localhost:28765)",
		bridge_offline = "● Bridge: Kapalı — Blender'dan 'PNG Bridge Başlat'a bas",
		bridge_checking = "◐ Bridge kontrol ediliyor...",
		btn_bridge_check = "🔄 Kontrol",
		bridge_guide = "İpucu: Blender > Kanır Face > Dışa Aktar > '🚀 PNG Bridge Başlat' ile tek tık açabilirsin.",
		keep_sub_off = "☐ Alt Klasörleri Koru: KAPALI (Direkt seçilen klasöre indirir)",
		keep_sub_on = "☑ Alt Klasörleri Koru: AÇIK (Facepack alt klasörlerini korur)",
	},
	EN = {
		tab_anim = "Face Animation",
		tab_export = "PNG Export",
		sec_setup = "1 · RIG SETUP",
		sec_json = "2 · BLENDER JSON & FACE PREVIEW",
		sec_merge = "3 · BODY + FACE PREVIEW & CUTSCENE",
		sec_eclipse = "ECLIPSE ANIMATOR (BODY + FACE)",
		sec_apex = "APEX ANIMATOR (BODY + FACE)",
		sec_phase = "PHASE ANIMATOR (BODY + FACE)",
		sec_styl = "STYL ANIMATOR (BODY + FACE)",
		sec_moon = "MOON ANIMATOR 2 (BODY + FACE)",
		sec_export = "ADVANCED · EXTRA EXPORTS",
		cutscene_name_ph = "Cutscene name (e.g. Intro_Scene1) — blank = auto",
		eclipse_none = "Eclipse Save: (No saves found in ServerStorage)",
		eclipse_sel = "Eclipse Save: %s (%d/%d)",
		btn_eclipse_bind = "📥 Bind Body Anim from Eclipse",
		btn_eclipse_inject = "☀ Inject Face into Selected Eclipse Save",
		eclipse_hint = "Tip: Save your project in Eclipse, then inject face keys directly or bind its body anim!",
		ok_eclipse_bind = "Bound from Eclipse: %s → %s (%d frames)",
		ok_eclipse_inject = "Injected into Eclipse: %s / %s (%d keys) · Re-open save in Eclipse!",
		err_eclipse_none = "No Eclipse Animator save found! Save a project in Eclipse first.",
		err_eclipse_norig = "No matching Rig (Model) found in this Eclipse save!",
		apex_none = "Apex Save: (No __ApexAnimatorSaves found on Rigs)",
		apex_sel = "Apex Save: %s / %s (%d/%d)",
		btn_apex_inject = "⚡ Inject Face into Selected Apex Save",
		apex_hint = "Tip: Save your project in Apex Animator (inside Rig.__ApexAnimatorSaves), then inject face & re-open in Apex!",
		ok_apex_inject = "Injected into Apex: %s / %s (%d keys) · Re-open save in Apex!",
		err_apex_none = "No Apex Animator save found! Save a project in Apex Animator first.",
		err_apex_decode = "Failed to decode Apex save data: %s",
		phase_none = "Phase Save: (No saves in ServerStorage.PhaseAnimatorSaves)",
		phase_sel = "Phase Save: %s (%d/%d)",
		btn_phase_inject = "◈ Inject Face into Selected Phase Save",
		btn_phase_bake = "🎬 Bake Cutscene Pack from Phase Save (In-Game)",
		phase_hint = "Tip: Save your project in Phase Animator, then inject face! Use 'Bake Cutscene Pack' above for in-game playback.",
		ok_phase_inject = "Injected into Phase: %s / %s (%d keys) · Re-open save in Phase!",
		err_phase_none = "No Phase Animator save found! Save a project in Phase Animator first.",
		err_phase_decode = "Failed to decode Phase save data: %s",
		styl_none = "Styl Save: (No saves in ServerStorage.StylAnimator)",
		styl_sel = "Styl Save: %s (%d/%d)",
		btn_styl_inject = "★ Inject Face into Selected Styl Save",
		styl_hint = "Tip: Save your project in Styl Animator (ServerStorage.StylAnimator > Rig Animations), then inject face & re-open in Styl!",
		ok_styl_inject = "Injected into Styl: %s / %s (%d keys) · Re-open save in Styl!",
		err_styl_none = "No Styl Animator save found! Save a project in Styl Animator first.",
		err_styl_decode = "Failed to decode Styl save data: %s",
		lb_idle = "🔌 Blender Live Bridge · Ready",
		lb_btn_check = "🔌 Check",
		lb_btn_pull_face = "⚡ Pull Face (Blender)",
		lb_btn_pull_both = "🔥 Pull Body + Face (RBXMonkey)",
		lb_ok_health = "🟢 Connected: %s (%.0f FPS · F%d–F%d) · RBXMonkey %s",
		lb_ok_pull = "Pulled Face from Blender: %s (%.0f FPS · %d bytes) · Ready!",
		lb_ok_pull_both = "Pulled Body + Face: %s (%d body KFs · %.2fs) · Ready to Inject or Preview!",
		lb_body_inject_off = "☐ Inject: Face Only (Click to include Body KFS)",
		lb_body_inject_on = "☑ Inject: Body + Face (Eclipse / Apex / Phase / Styl / Moon)",
		lb_err_conn = "Cannot reach Blender Live Bridge — Start it in Blender's Export tab!",
		anim_hint = "Select your R6/R15 Rig in Explorer and choose a setup mode:",
		mode_clean = "✨ Clean Decal",
		mode_motor = "⚙ Motor6D",
		mode_clean_desc = "Static Head Decals only (zero extra parts, instant expression swaps).",
		mode_motor_desc = "Recommended: Sliding, 2D roll rotation, scaling, Dual Eyes & Eclipse ready.",
		btn_setup = "Setup Face System on Rig",
		btn_clear_json = "X Clear",
		btn_reset_rig = "↺ Reset Rig & Face",
		ok_reset_rig = "Rig & Face reset (all Motor6Ds and face layers restored to rest pose).",
		err_rig_not_setup = "⚠ Face rig not set up! Click 'Setup Face System on Rig' first.",
		err_rig_missing_eye = "⚠ Eye rig not found! Please re-run 'Setup Face System on Rig'.",
		err_rig_missing_mouth = "⚠ Mouth rig not found! Please re-run 'Setup Face System on Rig'.",
		err_rig_missing_face = "⚠ Full Face rig not found! Please re-run 'Setup Face System on Rig'.",
		err_rig_need_motor = "⚠ Dual Eyes (Left/Right) require '⚙ Motor6D' mode — re-setup rig!",
		sec_saved_packs = "SAVED CUTSCENE PACKS (CLICK TO PREVIEW)",
		playing_pack = "Previewing Cutscene Pack · %s",
		pill_rig_none = "● Rig: None",
		pill_rig_ready = "✓ Rig: %s (%s)",
		pill_rig_unsetup = "◐ Rig: %s (Not Setup)",
		pill_json_none = "● JSON: Empty",
		pill_json_ok = "✓ JSON: %.2fs · %g FPS · %dF",
		pill_json_file = "✓ JSON: File Loaded",
		pill_json_err = "⚠ JSON: Invalid",
		fps_mm_title = "⚠ FPS Mismatch Detected",
		fps_mm_body = "Current animation: %g FPS\n%s (%s): %g FPS\n\nRe-pull non-destructively from Blender at %g FPS and auto-inject, or inject as-is.",
		fps_mm_repull = "⚡ Re-Pull %g FPS & Inject (Blender)",
		fps_mm_asis = "▶ Inject As-Is (%g FPS)",
		fps_mm_cancel = "X Cancel",
		fps_mm_pulling = "⏳ Re-pulling at %g FPS from Blender...",
		pill_body_auto = "○ Body: Auto",
		pill_body_ok = "✓ Body: %s",
		moon_hint = "Tip: Save your project in Moon Animator 2, then inject! (Note: Moon 'Export Rigs' does not export decals in-game — use Cutscene Pack for in-game!)",
		moon_none = "Moon Save: (No saves in ServerStorage.MoonAnimator2Saves)",
		moon_sel = "Moon Save: %s (%d/%d)",
		btn_moon_refresh = "Refresh",
		btn_moon_next = "Switch ›",
		btn_moon_new = "+ New",
		ch_face = "Face",
		ch_eye = "Eyes",
		ch_mouth = "Mouth",
		ch_hide_orig = "Hide Orig",
		btn_moon_inject = "🌙 Export to Selected Moon File",
		btn_moon_save_bake = "🎬 Bake Cutscene Pack from Moon Save (In-Game)",
		btn_moon_bake = "🎬 Create Cutscene Pack (Single Folder)",
		btn_adv_closed = "▸ Eclipse / Apex / Phase / Styl / Moon & Advanced",
		btn_adv_open = "▾ Eclipse / Apex / Phase / Styl / Moon & Advanced",
		ok_moon_new = "Created Moon Save: %s",
		ok_moon_inject = "Exported to Moon: %s (%d ch, %d keys) · Re-open file in Moon!",
		ok_moon_bake = "Cutscene Pack ready: ReplicatedStorage.RBXCutscenes.%s (%d face keys%s)",
		err_moon_none = "First uncheck 'Rig Animation' in Moon → 'New Moon 2 File' → File > Save!",
		err_moon_no_face = "No face data found! Paste Blender JSON or load a .json file first.",
		ok_setup_clean = "Ready (Clean Head Decal): %s · Cutscene ready!",
		ok_setup_motor = "Ready (Animated Motor6D): %s · Eclipse / rbxmonkey / Cutscene ready!",
		json_ph = "Click 'Copy for Studio' in Blender, then paste (Ctrl+V) here...",
		btn_play = "▶  Face Preview",
		btn_stop = "⏹  Stop",
		merge_hint = "Select your rbxmonkey KeyframeSequence -> Bind -> Preview Body + Face together or Merge!",
		kfs_none = "Bound Body KFS: (None — auto-detects from AnimSaves)",
		kfs_bound = "Bound Body KFS: %s (%d frames)",
		btn_bind_kfs = "📌 Bind Selected Body KeyframeSequence",
		btn_play_both = "▶  Preview Both (Body+Face)",
		btn_merge_kfs = "🔗 Merge (Body KFS + Face -> New KFS)",
		btn_save_mod = "Save ModuleScript (RBXFaceAnims)",
		btn_save_kfs = "Create Face-Only KeyframeSequence",
		btn_make_script = "📜 Create In-Game Cutscene Script",
		ready = "Ready — Select a Rig or rbxmonkey KeyframeSequence.",
		err_no_head = "No 'Head' found in selection! Select an R6/R15 Rig.",
		err_no_kfs = "Select a KeyframeSequence in Explorer (or have one in Rig.AnimSaves)!",
		ok_setup = "Ready: %s (Motor6D + Decal · Eclipse/rbxmonkey)",
		ok_bound_kfs = "Bound: %s (%d frames) — Ready for Combined Preview or Merge!",
		stopped = "Preview stopped, rig restored to rest pose.",
		err_json = "Paste valid Blender JSON (or save one in RBXFaceAnims)!",
		playing = "Playing Face · %s · Bounds:%s · %.2fs",
		playing_both = "Playing Combined · %s + Face · %.2fs",
		preloading = "Preloading face textures (%d Decals)...",
		preload_progress = "Loading faces... %d / %d",
		preload_hint = "Click Preview again to play immediately",
		preload_partial_warn = "⚠ %d face(s) failed to load (%s) — Playing anyway",
		preload_skipped = "Preload skipped — Playing immediately",
		btn_load_json = "📂 .json",
		json_loaded_file = "Loaded JSON: %s (%.1f KB · %.2fs · %d frames)",
		scrub_paused = "Paused · %.2fs / %.2fs (Frame %d)",
		saved_mod = "Saved: ReplicatedStorage.RBXFaceAnims.%s",
		saved_kfs = "KeyframeSequence ready (%d frames): %s (Eclipse/rbxmonkey!)",
		merged_kfs = "Merged (%d frames): %s (Body + Face Motor6D + Decal Markers!)",
		made_script = "Cutscene Script created: %s",
		sec_png = "FACEPACK PNG EXPORTER (SIDE TOOL)",
		exp_hint = "Select a Facepack (Parts with Decals) in Explorer to download transparent PNGs.",
		btn_scan = "Scan Selected Decals",
		btn_export = "Download Transparent PNGs (Bridge)",
		exp_ph = "-- Scanned Decals appear here --",
		exp_none = "Nothing selected in Explorer!",
		exp_found = "Found: %d Decals!",
		exp_ok = "Success! %s",
		exp_nobridge = "Bridge offline! Click '🚀 Start PNG Bridge' in Blender > Kanır Face > Export.",
		bridge_online = "✓ Bridge: Online (localhost:28765)",
		bridge_offline = "● Bridge: Offline — Click 'Start PNG Bridge' in Blender",
		bridge_checking = "◐ Checking Bridge...",
		btn_bridge_check = "🔄 Check",
		bridge_guide = "Tip: Start with 1 click in Blender > Kanır Face > Export > '🚀 Start PNG Bridge'.",
		keep_sub_off = "☐ Keep Subfolders: OFF (Exports directly into chosen folder)",
		keep_sub_on = "☑ Keep Subfolders: ON (Preserves Facepack subfolder structure)",
	},
}

local function L(key)
	return (LANG[currentLang] and LANG[currentLang][key]) or LANG.TR[key] or key
end

-- ============================================================================
-- THEME PALETTE (Kanır Monochrome Obsidian + Semantic Studio Accents)
-- ============================================================================
local C = {
	bg = Color3.fromRGB(10, 10, 13),
	header = Color3.fromRGB(14, 14, 18),
	card = Color3.fromRGB(19, 20, 25),
	input = Color3.fromRGB(11, 12, 16),
	stroke = Color3.fromRGB(40, 42, 52),
	strokeHi = Color3.fromRGB(74, 78, 94),
	text = Color3.fromRGB(245, 245, 248),
	muted = Color3.fromRGB(142, 146, 162),
	white = Color3.fromRGB(255, 255, 255),
	black = Color3.fromRGB(5, 5, 5),
	blue = Color3.fromRGB(59, 130, 246),
	green = Color3.fromRGB(34, 178, 108),
	red = Color3.fromRGB(220, 74, 80),
	purple = Color3.fromRGB(136, 92, 230),
	amber = Color3.fromRGB(224, 142, 42),
	tabIdle = Color3.fromRGB(26, 27, 34),
}

local function brighten(col, amt)
	return Color3.new(
		math.min(1, col.R + amt),
		math.min(1, col.G + amt),
		math.min(1, col.B + amt)
	)
end

local function addCorner(inst, r)
	local c = Instance.new("UICorner")
	c.CornerRadius = UDim.new(0, r or 8)
	c.Parent = inst
	return c
end

local function addStroke(inst, col, thick)
	local s = Instance.new("UIStroke")
	s.Color = col or C.stroke
	s.Thickness = thick or 1
	s.ApplyStrokeMode = Enum.ApplyStrokeMode.Border
	s.Parent = inst
	return s
end

local function addPadding(inst, l, r, t, b)
	local p = Instance.new("UIPadding")
	p.PaddingLeft = UDim.new(0, l or 10)
	p.PaddingRight = UDim.new(0, r or l or 10)
	p.PaddingTop = UDim.new(0, t or 10)
	p.PaddingBottom = UDim.new(0, b or t or 10)
	p.Parent = inst
	return p
end

-- ============================================================================
-- PLUGIN TOOLBAR & WIDGET
-- ============================================================================
local KANIR_LOGO_ASSET = "rbxassetid://73823437884474"
local KANIR_TOOLBAR_ICON = "rbxassetid://91890381167636"

local toolbar = plugin:CreateToolbar("Kanır RBX Face Importer")
local toggleBtn = toolbar:CreateButton(
	"KanirRBXFaceImporter",
	"Kanır RBX Face Importer — Blender Face Animator -> Motor6D/Decal (Cutscene/Eclipse) + PNG Exporter",
	KANIR_TOOLBAR_ICON,
	"Kanır Face Importer"
)
toggleBtn.ClickableWhenViewportHidden = true

local widgetInfo = DockWidgetPluginGuiInfo.new(
	Enum.InitialDockState.Float, false, false, 425, 620, 340, 440
)
local widget = plugin:CreateDockWidgetPluginGui("RBXFaceStudioWidget", widgetInfo)
widget.Title = "Kanır RBX Face Importer v5.50"

local root = Instance.new("Frame")
root.Size = UDim2.fromScale(1, 1)
root.BackgroundColor3 = C.bg
root.BorderSizePixel = 0
root.Parent = widget

-- === HEADER BAR (KANIR TRANSPARENT K PNG LOGO) ===
local header = Instance.new("Frame")
header.Size = UDim2.new(1, 0, 0, 52)
header.BackgroundColor3 = C.header
header.BorderSizePixel = 0
header.Parent = root

local headerLine = Instance.new("Frame")
headerLine.Size = UDim2.new(1, 0, 0, 1)
headerLine.Position = UDim2.new(0, 0, 1, -1)
headerLine.BackgroundColor3 = C.stroke
headerLine.BorderSizePixel = 0
headerLine.Parent = header

-- Transparent white K logo PNG aligned inline as the 'K' of KANIR
local kLogoImg = Instance.new("ImageLabel")
kLogoImg.Size = UDim2.fromOffset(22, 22)
kLogoImg.Position = UDim2.fromOffset(10, 6)
kLogoImg.BackgroundTransparency = 1
kLogoImg.Image = KANIR_LOGO_ASSET
kLogoImg.ScaleType = Enum.ScaleType.Fit
kLogoImg.Parent = header

local titleLbl = Instance.new("TextLabel")
titleLbl.Size = UDim2.new(0, 58, 0, 18)
titleLbl.Position = UDim2.fromOffset(29, 8)
titleLbl.BackgroundTransparency = 1
titleLbl.Text = "ANIR"
titleLbl.TextColor3 = C.white
titleLbl.TextXAlignment = Enum.TextXAlignment.Left
titleLbl.Font = Enum.Font.GothamBlack
titleLbl.TextSize = 15
titleLbl.Parent = header

local verBadge = Instance.new("TextLabel")
verBadge.Size = UDim2.fromOffset(36, 16)
verBadge.Position = UDim2.fromOffset(82, 9)
verBadge.BackgroundColor3 = Color3.fromRGB(28, 29, 36)
verBadge.TextColor3 = Color3.fromRGB(220, 224, 236)
verBadge.Text = "v5.50"
verBadge.Font = Enum.Font.GothamBold
verBadge.TextSize = 9
verBadge.Parent = header
addCorner(verBadge, 8)
addStroke(verBadge, C.strokeHi, 1)

local subtitleLbl = Instance.new("TextLabel")
subtitleLbl.Size = UDim2.new(1, -100, 0, 14)
subtitleLbl.Position = UDim2.fromOffset(14, 30)
subtitleLbl.BackgroundTransparency = 1
subtitleLbl.Text = "RBX FACE IMPORTER"
subtitleLbl.TextColor3 = C.muted
subtitleLbl.TextXAlignment = Enum.TextXAlignment.Left
subtitleLbl.Font = Enum.Font.GothamBold
subtitleLbl.TextSize = 10
subtitleLbl.Parent = header

local langBtn = Instance.new("TextButton")
langBtn.Size = UDim2.fromOffset(60, 26)
langBtn.Position = UDim2.new(1, -72, 0.5, -13)
langBtn.BackgroundColor3 = C.tabIdle
langBtn.TextColor3 = C.text
langBtn.Font = Enum.Font.GothamBold
langBtn.TextSize = 11
langBtn.Text = currentLang == "TR" and "TR / EN" or "EN / TR"
langBtn.AutoButtonColor = false
langBtn.Parent = header
addCorner(langBtn, 6)
addStroke(langBtn, C.stroke, 1)

-- === SEGMENTED TAB BAR ===
local tabWrap = Instance.new("Frame")
tabWrap.Size = UDim2.new(1, -24, 0, 34)
tabWrap.Position = UDim2.fromOffset(12, 60)
tabWrap.BackgroundColor3 = C.input
tabWrap.Parent = root
addCorner(tabWrap, 8)
addStroke(tabWrap, C.stroke, 1)
addPadding(tabWrap, 3, 3, 3, 3)

local tabLayout = Instance.new("UIListLayout")
tabLayout.FillDirection = Enum.FillDirection.Horizontal
tabLayout.Padding = UDim.new(0, 4)
tabLayout.Parent = tabWrap

local function makeSegTab(text)
	local b = Instance.new("TextButton")
	b.Size = UDim2.new(0.5, -2, 1, 0)
	b.BackgroundColor3 = C.tabIdle
	b.TextColor3 = C.text
	b.Font = Enum.Font.GothamBold
	b.TextSize = 12
	b.Text = text
	b.AutoButtonColor = false
	b.Parent = tabWrap
	addCorner(b, 6)
	return b
end

local tabAnimBtn = makeSegTab(L("tab_anim"))
local tabExportBtn = makeSegTab(L("tab_export"))

-- === SCROLLING CONTENT PAGES ===
local function makeScrollPage()
	local sf = Instance.new("ScrollingFrame")
	sf.Size = UDim2.new(1, 0, 1, -148)
	sf.Position = UDim2.fromOffset(0, 102)
	sf.BackgroundTransparency = 1
	sf.BorderSizePixel = 0
	sf.ScrollBarThickness = 4
	sf.ScrollBarImageColor3 = C.strokeHi
	sf.CanvasSize = UDim2.new(0, 0, 0, 0)
	sf.AutomaticCanvasSize = Enum.AutomaticSize.Y
	sf.Parent = root
	addPadding(sf, 12, 12, 4, 12)
	local l = Instance.new("UIListLayout")
	l.Padding = UDim.new(0, 10)
	l.SortOrder = Enum.SortOrder.LayoutOrder
	l.Parent = sf
	return sf
end

local pageAnim = makeScrollPage()
local pageExport = makeScrollPage()
pageExport.Visible = false

local function setActiveTab(which)
	pageAnim.Visible = (which == "ANIM")
	pageExport.Visible = (which == "EXPORT")
	tabAnimBtn.BackgroundColor3 = (which == "ANIM") and C.white or Color3.fromRGB(0, 0, 0)
	tabAnimBtn.BackgroundTransparency = (which == "ANIM") and 0 or 1
	tabAnimBtn.TextColor3 = (which == "ANIM") and C.black or C.muted
	tabExportBtn.BackgroundColor3 = (which == "EXPORT") and C.white or Color3.fromRGB(0, 0, 0)
	tabExportBtn.BackgroundTransparency = (which == "EXPORT") and 0 or 1
	tabExportBtn.TextColor3 = (which == "EXPORT") and C.black or C.muted
end
setActiveTab("ANIM")

tabAnimBtn.MouseButton1Click:Connect(function() setActiveTab("ANIM") end)
tabExportBtn.MouseButton1Click:Connect(function() setActiveTab("EXPORT") end)

-- === BOTTOM STATUS BAR (WITH LEFT ACCENT & ICON FEEDBACK) ===
local statusBar = Instance.new("Frame")
statusBar.Size = UDim2.new(1, -24, 0, 34)
statusBar.Position = UDim2.new(0, 12, 1, -42)
statusBar.BackgroundColor3 = C.header
statusBar.ClipsDescendants = true
statusBar.Parent = root
addCorner(statusBar, 7)
local statusStroke = addStroke(statusBar, C.stroke, 1)

local statusAccent = Instance.new("Frame")
statusAccent.Size = UDim2.new(0, 3, 1, 0)
statusAccent.Position = UDim2.fromOffset(0, 0)
statusAccent.BackgroundColor3 = C.white
statusAccent.BorderSizePixel = 0
statusAccent.Parent = statusBar

local statusDot = Instance.new("Frame")
statusDot.Size = UDim2.fromOffset(8, 8)
statusDot.Position = UDim2.new(0, 12, 0.5, -4)
statusDot.BackgroundColor3 = C.white
statusDot.BorderSizePixel = 0
statusDot.Parent = statusBar
addCorner(statusDot, 4)

local statusLbl = Instance.new("TextLabel")
statusLbl.Size = UDim2.new(1, -34, 1, 0)
statusLbl.Position = UDim2.fromOffset(26, 0)
statusLbl.BackgroundTransparency = 1
statusLbl.Text = L("ready")
statusLbl.TextColor3 = C.text
statusLbl.TextXAlignment = Enum.TextXAlignment.Left
statusLbl.TextTruncate = Enum.TextTruncate.AtEnd
statusLbl.Font = Enum.Font.GothamMedium
statusLbl.TextSize = 11
statusLbl.Parent = statusBar

local function setStatus(text, col)
	local accentCol = col or C.white
	statusLbl.Text = text
	statusDot.BackgroundColor3 = accentCol
	statusAccent.BackgroundColor3 = accentCol
	statusStroke.Color = col and col or C.stroke
	statusLbl.TextColor3 = col and brighten(col, 0.28) or C.text
end

-- === UI BUILDER HELPERS ===
local function makeCard(parent, titleText, order)
	local card = Instance.new("Frame")
	card.Size = UDim2.new(1, 0, 0, 0)
	card.AutomaticSize = Enum.AutomaticSize.Y
	card.BackgroundColor3 = C.card
	card.LayoutOrder = order
	card.Parent = parent
	addCorner(card, 9)
	addStroke(card, C.stroke, 1)
	addPadding(card, 11, 11, 10, 11)

	local l = Instance.new("UIListLayout")
	l.Padding = UDim.new(0, 8)
	l.SortOrder = Enum.SortOrder.LayoutOrder
	l.Parent = card

	local hdr = Instance.new("TextLabel")
	hdr.Size = UDim2.new(1, 0, 0, 16)
	hdr.BackgroundTransparency = 1
	hdr.Text = titleText
	hdr.TextColor3 = C.muted
	hdr.TextXAlignment = Enum.TextXAlignment.Left
	hdr.Font = Enum.Font.GothamBold
	hdr.TextSize = 10
	hdr.LayoutOrder = 0
	hdr.Parent = card
	return card, hdr
end

local function makeSubLabel(parent, text, order)
	local lbl = Instance.new("TextLabel")
	lbl.Size = UDim2.new(1, 0, 0, 0)
	lbl.AutomaticSize = Enum.AutomaticSize.Y
	lbl.BackgroundTransparency = 1
	lbl.Text = text
	lbl.TextColor3 = C.muted
	lbl.TextXAlignment = Enum.TextXAlignment.Left
	lbl.TextWrapped = true
	lbl.Font = Enum.Font.GothamMedium
	lbl.TextSize = 11
	lbl.LayoutOrder = order
	lbl.Parent = parent
	return lbl
end

local function makeBtn(parent, text, bg, order, wScale, wOff)
	local b = Instance.new("TextButton")
	b.Size = UDim2.new(wScale or 1, wOff or 0, 0, 34)
	b.BackgroundColor3 = bg
	b.TextColor3 = Color3.new(1, 1, 1)
	b.Text = text
	b.Font = Enum.Font.GothamBold
	b.TextSize = 12
	b.AutoButtonColor = false
	b.LayoutOrder = order
	addCorner(b, 7)
	b.MouseEnter:Connect(function() b.BackgroundColor3 = brighten(bg, 0.08) end)
	b.MouseLeave:Connect(function() b.BackgroundColor3 = bg end)
	b.Parent = parent
	return b
end

-- ============================================================================
-- TAB 1: LIVE PIPELINE FEEDBACK STRIP + CARDS (SETUP, JSON, CUTSCENE, ADVANCED)
-- ============================================================================
local statusStrip = Instance.new("Frame")
statusStrip.Size = UDim2.new(1, 0, 0, 26)
statusStrip.BackgroundColor3 = C.header
statusStrip.LayoutOrder = 0
statusStrip.Parent = pageAnim
addCorner(statusStrip, 7)
addStroke(statusStrip, C.stroke, 1)
addPadding(statusStrip, 5, 5, 3, 3)

local stripLayout = Instance.new("UIListLayout")
stripLayout.FillDirection = Enum.FillDirection.Horizontal
stripLayout.Padding = UDim.new(0, 4)
stripLayout.Parent = statusStrip

local function makeStatusPill(wScale)
	local p = Instance.new("TextLabel")
	p.Size = UDim2.new(wScale, -3, 1, 0)
	p.BackgroundColor3 = C.input
	p.TextColor3 = C.muted
	p.Font = Enum.Font.GothamBold
	p.TextSize = 9
	p.TextTruncate = Enum.TextTruncate.AtEnd
	p.TextXAlignment = Enum.TextXAlignment.Center
	p.Parent = statusStrip
	addCorner(p, 5)
	local st = addStroke(p, C.stroke, 1)
	return p, st
end

local pillRigLbl, pillRigStroke = makeStatusPill(0.36)
local pillJsonLbl, pillJsonStroke = makeStatusPill(0.34)
local pillBodyLbl, pillBodyStroke = makeStatusPill(0.30)
pillRigLbl.Text = L("pill_rig_none")
pillJsonLbl.Text = L("pill_json_none")
pillBodyLbl.Text = L("pill_body_auto")

local selectedSetupMode = plugin:GetSetting("RBXFaceSetupMode") or "CLEAN_DECAL"
if selectedSetupMode ~= "CLEAN_DECAL" and selectedSetupMode ~= "MOTOR6D" then
	selectedSetupMode = "CLEAN_DECAL"
end

local cardSetup, hdrSetup = makeCard(pageAnim, L("sec_setup"), 1)
local animHintLbl = makeSubLabel(cardSetup, L("anim_hint"), 1)

local modeRow = Instance.new("Frame")
modeRow.Size = UDim2.new(1, 0, 0, 30)
modeRow.BackgroundTransparency = 1
modeRow.LayoutOrder = 2
modeRow.Parent = cardSetup
local modeRowLayout = Instance.new("UIListLayout")
modeRowLayout.FillDirection = Enum.FillDirection.Horizontal
modeRowLayout.Padding = UDim.new(0, 6)
modeRowLayout.Parent = modeRow

local modeCleanBtn = Instance.new("TextButton")
modeCleanBtn.Size = UDim2.new(0.5, -3, 1, 0)
modeCleanBtn.Text = L("mode_clean")
modeCleanBtn.Font = Enum.Font.GothamBold
modeCleanBtn.TextSize = 11
modeCleanBtn.AutoButtonColor = false
modeCleanBtn.LayoutOrder = 1
modeCleanBtn.Parent = modeRow
addCorner(modeCleanBtn, 6)
addStroke(modeCleanBtn, C.stroke, 1)

local modeMotorBtn = Instance.new("TextButton")
modeMotorBtn.Size = UDim2.new(0.5, -3, 1, 0)
modeMotorBtn.Text = L("mode_motor")
modeMotorBtn.Font = Enum.Font.GothamBold
modeMotorBtn.TextSize = 11
modeMotorBtn.AutoButtonColor = false
modeMotorBtn.LayoutOrder = 2
modeMotorBtn.Parent = modeRow
addCorner(modeMotorBtn, 6)
addStroke(modeMotorBtn, C.stroke, 1)

local modeDescLbl = makeSubLabel(cardSetup, "", 3)
modeDescLbl.TextSize = 10

local function refreshSetupModeUI()
	local isClean = (selectedSetupMode == "CLEAN_DECAL")
	modeCleanBtn.BackgroundColor3 = isClean and C.white or C.tabIdle
	modeCleanBtn.TextColor3 = isClean and C.black or C.muted
	modeMotorBtn.BackgroundColor3 = (not isClean) and C.white or C.tabIdle
	modeMotorBtn.TextColor3 = (not isClean) and C.black or C.muted
	modeDescLbl.Text = isClean and L("mode_clean_desc") or L("mode_motor_desc")
end
refreshSetupModeUI()

modeCleanBtn.MouseButton1Click:Connect(function()
	selectedSetupMode = "CLEAN_DECAL"
	plugin:SetSetting("RBXFaceSetupMode", selectedSetupMode)
	refreshSetupModeUI()
end)
modeMotorBtn.MouseButton1Click:Connect(function()
	selectedSetupMode = "MOTOR6D"
	plugin:SetSetting("RBXFaceSetupMode", selectedSetupMode)
	refreshSetupModeUI()
end)

local setupRigBtn = makeBtn(cardSetup, L("btn_setup"), C.blue, 4)

local cardJson, hdrJson = makeCard(pageAnim, L("sec_json"), 2)

local jsonMetaRow = Instance.new("Frame")
-- === KANIR LIVE STUDIO BRIDGE BAR (Phase 1+2+3: Health, Pull Face, Pull Body+Face, Body Inject Toggle) ===
do
	local lbWrap = Instance.new("Frame")
	lbWrap.Size = UDim2.new(1, 0, 0, 115)
	lbWrap.BackgroundColor3 = Color3.fromRGB(22, 28, 38)
	lbWrap.LayoutOrder = 0
	lbWrap.Parent = cardJson
	addCorner(lbWrap, 7)
	addStroke(lbWrap, Color3.fromRGB(48, 128, 185), 1)
	addPadding(lbWrap, 8, 8, 6, 6)
	local lbList = Instance.new("UIListLayout")
	lbList.Padding = UDim.new(0, 5)
	lbList.SortOrder = Enum.SortOrder.LayoutOrder
	lbList.Parent = lbWrap

	local lbStatus = Instance.new("TextLabel")
	lbStatus.Size = UDim2.new(1, 0, 0, 14)
	lbStatus.BackgroundTransparency = 1
	lbStatus.Text = L("lb_idle")
	lbStatus.TextColor3 = Color3.fromRGB(130, 200, 245)
	lbStatus.TextXAlignment = Enum.TextXAlignment.Left
	lbStatus.TextTruncate = Enum.TextTruncate.AtEnd
	lbStatus.Font = Enum.Font.Code
	lbStatus.TextSize = 10
	lbStatus.LayoutOrder = 1
	lbStatus.Parent = lbWrap

	local lbBtnRow = Instance.new("Frame")
	lbBtnRow.Size = UDim2.new(1, 0, 0, 26)
	lbBtnRow.BackgroundTransparency = 1
	lbBtnRow.LayoutOrder = 2
	lbBtnRow.Parent = lbWrap
	local lbBtnLay = Instance.new("UIListLayout")
	lbBtnLay.FillDirection = Enum.FillDirection.Horizontal
	lbBtnLay.Padding = UDim.new(0, 6)
	lbBtnLay.Parent = lbBtnRow

	local checkBtn = makeBtn(lbBtnRow, L("lb_btn_check"), Color3.fromRGB(46, 56, 74), 1, 0.34, -3)
	checkBtn.Size = UDim2.new(0.34, -3, 1, 0)
	checkBtn.TextSize = 11
	local pullBtn = makeBtn(lbBtnRow, L("lb_btn_pull_face"), Color3.fromRGB(26, 136, 196), 2, 0.66, -3)
	pullBtn.Size = UDim2.new(0.66, -3, 1, 0)
	pullBtn.TextSize = 11

	local pullBothBtn = makeBtn(lbWrap, L("lb_btn_pull_both"), Color3.fromRGB(132, 74, 212), 3, 1, 0)
	pullBothBtn.Size = UDim2.new(1, 0, 0, 26)
	pullBothBtn.TextSize = 11

	local bodyToggleBtn = Instance.new("TextButton")
	bodyToggleBtn.Size = UDim2.new(1, 0, 0, 22)
	bodyToggleBtn.BackgroundColor3 = Color3.fromRGB(30, 36, 48)
	bodyToggleBtn.TextColor3 = Color3.fromRGB(165, 178, 200)
	bodyToggleBtn.Text = L("lb_body_inject_off")
	bodyToggleBtn.Font = Enum.Font.GothamBold
	bodyToggleBtn.TextSize = 10
	bodyToggleBtn.AutoButtonColor = false
	bodyToggleBtn.LayoutOrder = 4
	bodyToggleBtn.Parent = lbWrap
	addCorner(bodyToggleBtn, 5)
	local bodyToggleStroke = addStroke(bodyToggleBtn, Color3.fromRGB(62, 74, 96), 1)

	C.includeBodyInInject = false
	C.refreshBodyInjectToggleUI = function()
		if C.includeBodyInInject then
			bodyToggleBtn.Text = L("lb_body_inject_on")
			bodyToggleBtn.BackgroundColor3 = Color3.fromRGB(32, 66, 54)
			bodyToggleBtn.TextColor3 = Color3.fromRGB(130, 245, 185)
			bodyToggleStroke.Color = Color3.fromRGB(62, 196, 130)
		else
			bodyToggleBtn.Text = L("lb_body_inject_off")
			bodyToggleBtn.BackgroundColor3 = Color3.fromRGB(30, 36, 48)
			bodyToggleBtn.TextColor3 = Color3.fromRGB(165, 178, 200)
			bodyToggleStroke.Color = Color3.fromRGB(62, 74, 96)
		end
	end
	bodyToggleBtn.MouseButton1Click:Connect(function()
		C.includeBodyInInject = not C.includeBodyInInject
		C.refreshBodyInjectToggleUI()
	end)

	C.liveBridge = {
		statusLbl = lbStatus,
		checkBtn = checkBtn,
		pullBtn = pullBtn,
		pullBothBtn = pullBothBtn,
		bodyToggleBtn = bodyToggleBtn,
		url = "http://localhost:28766",
	}
end

jsonMetaRow.Size = UDim2.new(1, 0, 0, 20)
jsonMetaRow.BackgroundTransparency = 1
jsonMetaRow.LayoutOrder = 1
jsonMetaRow.Parent = cardJson

local jsonLiveBadge = Instance.new("TextLabel")
jsonLiveBadge.Size = UDim2.new(1, -68, 1, 0)
jsonLiveBadge.BackgroundTransparency = 1
jsonLiveBadge.Text = L("pill_json_none")
jsonLiveBadge.TextColor3 = C.muted
jsonLiveBadge.TextXAlignment = Enum.TextXAlignment.Left
jsonLiveBadge.TextTruncate = Enum.TextTruncate.AtEnd
jsonLiveBadge.Font = Enum.Font.Code
jsonLiveBadge.TextSize = 10
jsonLiveBadge.Parent = jsonMetaRow

do
	local sp = Instance.new("TextLabel")
	sp.Size = UDim2.new(0.48, 0, 0, 18)
	sp.AnchorPoint = Vector2.new(1, 0.5)
	sp.Position = UDim2.new(1, -70, 0.5, 0)
	sp.BackgroundColor3 = Color3.fromRGB(54, 42, 18)
	sp.TextColor3 = Color3.fromRGB(255, 214, 110)
	sp.Text = ""
	sp.TextXAlignment = Enum.TextXAlignment.Center
	sp.TextTruncate = Enum.TextTruncate.AtEnd
	sp.Font = Enum.Font.GothamBold
	sp.TextSize = 9
	sp.Visible = false
	sp.Parent = jsonMetaRow
	addCorner(sp, 5)
	addStroke(sp, Color3.fromRGB(218, 162, 52), 1)
	C.savedJsonPill = sp
end

local clearJsonBtn = Instance.new("TextButton")
clearJsonBtn.Size = UDim2.fromOffset(64, 20)
clearJsonBtn.Position = UDim2.new(1, -64, 0, 0)
clearJsonBtn.BackgroundColor3 = C.tabIdle
clearJsonBtn.TextColor3 = C.muted
clearJsonBtn.Text = L("btn_clear_json")
clearJsonBtn.Font = Enum.Font.GothamBold
clearJsonBtn.TextSize = 9
clearJsonBtn.AutoButtonColor = false
clearJsonBtn.Parent = jsonMetaRow
addCorner(clearJsonBtn, 5)
addStroke(clearJsonBtn, C.stroke, 1)
clearJsonBtn.MouseEnter:Connect(function() clearJsonBtn.TextColor3 = C.white end)
clearJsonBtn.MouseLeave:Connect(function() clearJsonBtn.TextColor3 = C.muted end)

local jsonWrap = Instance.new("Frame")
jsonWrap.Size = UDim2.new(1, 0, 0, 112)
jsonWrap.BackgroundColor3 = C.input
jsonWrap.LayoutOrder = 2
jsonWrap.Parent = cardJson
addCorner(jsonWrap, 7)
local jsonWrapStroke = addStroke(jsonWrap, C.stroke, 1)
addPadding(jsonWrap, 8, 8, 6, 6)

local jsonInput = Instance.new("TextBox")
jsonInput.Size = UDim2.fromScale(1, 1)
jsonInput.BackgroundTransparency = 1
jsonInput.TextColor3 = Color3.fromRGB(215, 228, 255)
jsonInput.PlaceholderColor3 = Color3.fromRGB(95, 100, 116)
jsonInput.TextXAlignment = Enum.TextXAlignment.Left
jsonInput.TextYAlignment = Enum.TextYAlignment.Top
jsonInput.MultiLine = true
jsonInput.ClearTextOnFocus = false
jsonInput.TextWrapped = true
jsonInput.Font = Enum.Font.Code
jsonInput.TextSize = 11
jsonInput.PlaceholderText = L("json_ph")
jsonInput.Text = ""
jsonInput.Parent = jsonWrap

local playRow = Instance.new("Frame")
playRow.Size = UDim2.new(1, 0, 0, 34)
playRow.BackgroundTransparency = 1
playRow.LayoutOrder = 3
playRow.Parent = cardJson
local playRowLayout = Instance.new("UIListLayout")
playRowLayout.FillDirection = Enum.FillDirection.Horizontal
playRowLayout.Padding = UDim.new(0, 8)
playRowLayout.Parent = playRow

local playBtn = makeBtn(playRow, L("btn_play"), C.green, 1, 0.5, -4)
local stopBtn = makeBtn(playRow, L("btn_stop"), C.red, 2, 0.5, -4)

-- === FACE PRELOAD PROGRESS BAR (FLOATING ABOVE STATUS BAR — ALWAYS VISIBLE) ===
local preloadBarWrap = Instance.new("Frame")
preloadBarWrap.Size = UDim2.new(1, -24, 0, 40)
preloadBarWrap.Position = UDim2.new(0, 12, 1, -86)
preloadBarWrap.BackgroundColor3 = Color3.fromRGB(22, 24, 32)
preloadBarWrap.ZIndex = 20
preloadBarWrap.Visible = false
preloadBarWrap.Parent = root
addCorner(preloadBarWrap, 7)
addStroke(preloadBarWrap, C.amber, 1.5)
addPadding(preloadBarWrap, 8, 8, 5, 5)

local preloadLbl = Instance.new("TextLabel")
preloadLbl.Size = UDim2.new(1, 0, 0, 14)
preloadLbl.BackgroundTransparency = 1
preloadLbl.Text = ""
preloadLbl.TextColor3 = Color3.fromRGB(255, 215, 130)
preloadLbl.TextXAlignment = Enum.TextXAlignment.Left
preloadLbl.Font = Enum.Font.GothamBold
preloadLbl.TextSize = 10
preloadLbl.ZIndex = 21
preloadLbl.Parent = preloadBarWrap

local preloadTrack = Instance.new("Frame")
preloadTrack.Size = UDim2.new(1, 0, 0, 6)
preloadTrack.Position = UDim2.fromOffset(0, 18)
preloadTrack.BackgroundColor3 = Color3.fromRGB(34, 36, 46)
preloadTrack.BorderSizePixel = 0
preloadTrack.ZIndex = 21
preloadTrack.Parent = preloadBarWrap
addCorner(preloadTrack, 3)

local preloadFill = Instance.new("Frame")
preloadFill.Size = UDim2.new(0, 0, 1, 0)
preloadFill.BackgroundColor3 = C.amber
preloadFill.BorderSizePixel = 0
preloadFill.ZIndex = 22
preloadFill.Parent = preloadTrack
addCorner(preloadFill, 3)

-- Hidden 1x1 live ImageLabel warmer inside widget so Studio GPU actually decodes face textures!
do
	local warmBox = Instance.new("Frame")
	warmBox.Name = "RBXFacePreloadWarmer"
	warmBox.Size = UDim2.fromOffset(8, 8)
	warmBox.Position = UDim2.fromOffset(0, 0)
	warmBox.BackgroundTransparency = 1
	warmBox.ClipsDescendants = true
	warmBox.ZIndex = 0
	warmBox.Parent = root
end

-- === INTERACTIVE VIDEO-STYLE TIMELINE SCRUBBER BAR ===
local scrubWrap = Instance.new("Frame")
scrubWrap.Size = UDim2.new(1, 0, 0, 68)
scrubWrap.BackgroundColor3 = C.input
scrubWrap.LayoutOrder = 5
scrubWrap.Parent = cardJson
addCorner(scrubWrap, 7)
addStroke(scrubWrap, C.stroke, 1)
addPadding(scrubWrap, 8, 8, 6, 6)

local scrubTimeLbl = Instance.new("TextLabel")
scrubTimeLbl.Size = UDim2.new(1, 0, 0, 14)
scrubTimeLbl.Position = UDim2.fromOffset(0, 0)
scrubTimeLbl.BackgroundTransparency = 1
scrubTimeLbl.Text = "0.00s / 0.00s  ·  Frame 0 / 0"
scrubTimeLbl.TextColor3 = Color3.fromRGB(180, 205, 255)
scrubTimeLbl.TextXAlignment = Enum.TextXAlignment.Left
scrubTimeLbl.Font = Enum.Font.Code
scrubTimeLbl.TextSize = 11
scrubTimeLbl.Parent = scrubWrap

local scrubTrack = Instance.new("TextButton")
scrubTrack.Size = UDim2.new(1, 0, 0, 16)
scrubTrack.Position = UDim2.fromOffset(0, 17)
scrubTrack.BackgroundColor3 = Color3.fromRGB(36, 40, 54)
scrubTrack.Text = ""
scrubTrack.AutoButtonColor = false
scrubTrack.ClipsDescendants = false
scrubTrack.Parent = scrubWrap
addCorner(scrubTrack, 5)
addStroke(scrubTrack, C.stroke, 1)

local scrubFill = Instance.new("Frame")
scrubFill.Size = UDim2.new(0, 0, 1, 0)
scrubFill.BackgroundColor3 = C.blue
scrubFill.BorderSizePixel = 0
scrubFill.Parent = scrubTrack
addCorner(scrubFill, 5)

local scrubKnob = Instance.new("Frame")
scrubKnob.Size = UDim2.fromOffset(10, 18)
scrubKnob.AnchorPoint = Vector2.new(0.5, 0.5)
scrubKnob.Position = UDim2.new(0, 0, 0.5, 0)
scrubKnob.BackgroundColor3 = Color3.fromRGB(245, 248, 255)
scrubKnob.BorderSizePixel = 0
scrubKnob.ZIndex = 3
scrubKnob.Parent = scrubTrack
addCorner(scrubKnob, 4)

local scrubCtrlRow = Instance.new("Frame")
scrubCtrlRow.Size = UDim2.new(1, 0, 0, 22)
scrubCtrlRow.Position = UDim2.fromOffset(0, 36)
scrubCtrlRow.BackgroundTransparency = 1
scrubCtrlRow.Parent = scrubWrap
local scrubCtrlLayout = Instance.new("UIListLayout")
scrubCtrlLayout.FillDirection = Enum.FillDirection.Horizontal
scrubCtrlLayout.Padding = UDim.new(0, 5)
scrubCtrlLayout.Parent = scrubCtrlRow

local function makeMiniBtn(parent, txt, bg, order, wScale, wOff)
	local b = Instance.new("TextButton")
	b.Size = UDim2.new(wScale, wOff or 0, 1, 0)
	b.BackgroundColor3 = bg
	b.TextColor3 = Color3.new(1, 1, 1)
	b.Text = txt
	b.Font = Enum.Font.GothamBold
	b.TextSize = 10
	b.AutoButtonColor = false
	b.LayoutOrder = order
	addCorner(b, 5)
	b.MouseEnter:Connect(function() b.BackgroundColor3 = brighten(bg, 0.08) end)
	b.MouseLeave:Connect(function() b.BackgroundColor3 = bg end)
	b.Parent = parent
	return b
end

local scrubStartBtn = makeMiniBtn(scrubCtrlRow, "⏮", Color3.fromRGB(48, 54, 72), 1, 0.12, -3)
local scrubPrevBtn = makeMiniBtn(scrubCtrlRow, "◀ -1F", Color3.fromRGB(48, 54, 72), 2, 0.21, -3)
local scrubPauseBtn = makeMiniBtn(scrubCtrlRow, "⏸", C.amber, 3, 0.18, -3)
local scrubNextBtn = makeMiniBtn(scrubCtrlRow, "+1F ▶", Color3.fromRGB(48, 54, 72), 4, 0.21, -3)
local loadJsonFileBtn = makeMiniBtn(scrubCtrlRow, L("btn_load_json"), C.purple, 5, 0.28, -4)

local resetRigBtn = makeBtn(cardJson, L("btn_reset_rig"), Color3.fromRGB(48, 52, 66), 6)
resetRigBtn.Size = UDim2.new(1, 0, 0, 28)
resetRigBtn.TextSize = 11

-- === CARD 3: MOON-FREE BODY + FACE PREVIEW & CUTSCENE PACK ===
local cardMerge, hdrMerge = makeCard(pageAnim, L("sec_merge"), 3)
local mergeHintLbl = makeSubLabel(cardMerge, L("merge_hint"), 1)

local boundKfsLbl = Instance.new("TextLabel")
boundKfsLbl.Size = UDim2.new(1, 0, 0, 22)
boundKfsLbl.BackgroundColor3 = C.input
boundKfsLbl.TextColor3 = Color3.fromRGB(165, 200, 255)
boundKfsLbl.Text = "  " .. L("kfs_none")
boundKfsLbl.TextXAlignment = Enum.TextXAlignment.Left
boundKfsLbl.TextTruncate = Enum.TextTruncate.AtEnd
boundKfsLbl.Font = Enum.Font.Code
boundKfsLbl.TextSize = 11
boundKfsLbl.LayoutOrder = 2
boundKfsLbl.Parent = cardMerge
addCorner(boundKfsLbl, 6)
addStroke(boundKfsLbl, C.stroke, 1)

local bindKfsBtn = makeBtn(cardMerge, L("btn_bind_kfs"), Color3.fromRGB(58, 66, 88), 3)

local mergePlayRow = Instance.new("Frame")
mergePlayRow.Size = UDim2.new(1, 0, 0, 34)
mergePlayRow.BackgroundTransparency = 1
mergePlayRow.LayoutOrder = 4
mergePlayRow.Parent = cardMerge
local mergePlayLayout = Instance.new("UIListLayout")
mergePlayLayout.FillDirection = Enum.FillDirection.Horizontal
mergePlayLayout.Padding = UDim.new(0, 8)
mergePlayLayout.Parent = mergePlayRow

local playBothBtn = makeBtn(mergePlayRow, L("btn_play_both"), C.green, 1, 0.68, -4)
local stopBothBtn = makeBtn(mergePlayRow, L("btn_stop"), C.red, 2, 0.32, -4)

local cutsceneNameWrap = Instance.new("Frame")
cutsceneNameWrap.Size = UDim2.new(1, 0, 0, 28)
cutsceneNameWrap.BackgroundColor3 = C.input
cutsceneNameWrap.LayoutOrder = 5
cutsceneNameWrap.Parent = cardMerge
addCorner(cutsceneNameWrap, 6)
addStroke(cutsceneNameWrap, C.stroke, 1)
addPadding(cutsceneNameWrap, 8, 8, 2, 2)

local cutsceneNameInput = Instance.new("TextBox")
cutsceneNameInput.Size = UDim2.fromScale(1, 1)
cutsceneNameInput.BackgroundTransparency = 1
cutsceneNameInput.TextColor3 = C.text
cutsceneNameInput.PlaceholderColor3 = Color3.fromRGB(105, 112, 134)
cutsceneNameInput.TextXAlignment = Enum.TextXAlignment.Left
cutsceneNameInput.ClearTextOnFocus = false
cutsceneNameInput.Font = Enum.Font.Gotham
cutsceneNameInput.TextSize = 11
cutsceneNameInput.PlaceholderText = L("cutscene_name_ph")
cutsceneNameInput.Text = ""
cutsceneNameInput.Parent = cutsceneNameWrap

local moonBakeBtn = makeBtn(cardMerge, L("btn_moon_bake"), Color3.fromRGB(36, 132, 118), 6)

-- === SAVED CUTSCENE PACKS BROWSER (AUTO-LISTED, CLICK TO PREVIEW) ===
local savedPacksWrap = Instance.new("Frame")
savedPacksWrap.Size = UDim2.new(1, 0, 0, 0)
savedPacksWrap.AutomaticSize = Enum.AutomaticSize.Y
savedPacksWrap.BackgroundColor3 = C.input
savedPacksWrap.LayoutOrder = 7
savedPacksWrap.Visible = false
savedPacksWrap.Parent = cardMerge
addCorner(savedPacksWrap, 7)
addStroke(savedPacksWrap, C.stroke, 1)
addPadding(savedPacksWrap, 8, 8, 7, 7)

local savedPacksLayout = Instance.new("UIListLayout")
savedPacksLayout.Padding = UDim.new(0, 5)
savedPacksLayout.SortOrder = Enum.SortOrder.LayoutOrder
savedPacksLayout.Parent = savedPacksWrap

local savedPacksHdr = Instance.new("TextLabel")
savedPacksHdr.Size = UDim2.new(1, 0, 0, 14)
savedPacksHdr.BackgroundTransparency = 1
savedPacksHdr.Text = L("sec_saved_packs")
savedPacksHdr.TextColor3 = C.muted
savedPacksHdr.TextXAlignment = Enum.TextXAlignment.Left
savedPacksHdr.Font = Enum.Font.GothamBold
savedPacksHdr.TextSize = 9
savedPacksHdr.LayoutOrder = 0
savedPacksHdr.Parent = savedPacksWrap

local savedPacksList = Instance.new("Frame")
savedPacksList.Size = UDim2.new(1, 0, 0, 0)
savedPacksList.AutomaticSize = Enum.AutomaticSize.Y
savedPacksList.BackgroundTransparency = 1
savedPacksList.LayoutOrder = 1
savedPacksList.Parent = savedPacksWrap
local savedPacksListLayout = Instance.new("UIListLayout")
savedPacksListLayout.Padding = UDim.new(0, 4)
savedPacksListLayout.SortOrder = Enum.SortOrder.LayoutOrder
savedPacksListLayout.Parent = savedPacksList

-- === COLLAPSIBLE OPTIONAL SECTION (Moon Animator 2 + Channel Filters + Extra Exports) ===
local advOpen = false
local advToggleBtn = Instance.new("TextButton")
advToggleBtn.Size = UDim2.new(1, 0, 0, 28)
advToggleBtn.BackgroundColor3 = C.header
advToggleBtn.TextColor3 = C.muted
advToggleBtn.Text = "  " .. L("btn_adv_closed")
advToggleBtn.TextXAlignment = Enum.TextXAlignment.Left
advToggleBtn.Font = Enum.Font.GothamBold
advToggleBtn.TextSize = 11
advToggleBtn.AutoButtonColor = false
advToggleBtn.LayoutOrder = 4
advToggleBtn.Parent = pageAnim
addCorner(advToggleBtn, 7)
addStroke(advToggleBtn, C.stroke, 1)

local advWrap = Instance.new("Frame")
advWrap.Size = UDim2.new(1, 0, 0, 0)
advWrap.AutomaticSize = Enum.AutomaticSize.Y
advWrap.BackgroundTransparency = 1
advWrap.Visible = false
advWrap.LayoutOrder = 5
advWrap.Parent = pageAnim
do
	local advLayout = Instance.new("UIListLayout")
	advLayout.Padding = UDim.new(0, 10)
	advLayout.SortOrder = Enum.SortOrder.LayoutOrder
	advLayout.Parent = advWrap
end

advToggleBtn.MouseButton1Click:Connect(function()
	advOpen = not advOpen
	advWrap.Visible = advOpen
	advToggleBtn.Text = "  " .. (advOpen and L("btn_adv_open") or L("btn_adv_closed"))
	advToggleBtn.TextColor3 = advOpen and C.text or C.muted
end)

local cardEclipse, hdrEclipse = makeCard(advWrap, L("sec_eclipse"), 1)
do
	-- Distinct Eclipse Animator Brand Styling (Warm Solar Amber / Gold Theme)
	cardEclipse.BackgroundColor3 = Color3.fromRGB(28, 22, 16)
	local st = cardEclipse:FindFirstChildOfClass("UIStroke")
	if st then
		st.Color = Color3.fromRGB(215, 132, 36)
		st.Thickness = 1.5
	end
	hdrEclipse.Size = UDim2.new(1, 0, 0, 22)
	hdrEclipse.BackgroundTransparency = 0
	hdrEclipse.BackgroundColor3 = Color3.fromRGB(54, 34, 14)
	hdrEclipse.TextColor3 = Color3.fromRGB(255, 196, 86)
	hdrEclipse.TextSize = 11
	hdrEclipse.Text = "  ☀  " .. L("sec_eclipse")
	addCorner(hdrEclipse, 5)
	addStroke(hdrEclipse, Color3.fromRGB(165, 102, 28), 1)
end

local eclipseSaveLbl = Instance.new("TextLabel")
eclipseSaveLbl.Size = UDim2.new(1, 0, 0, 24)
eclipseSaveLbl.BackgroundColor3 = Color3.fromRGB(20, 16, 12)
eclipseSaveLbl.TextColor3 = Color3.fromRGB(255, 210, 125)
eclipseSaveLbl.Text = "  " .. L("eclipse_none")
eclipseSaveLbl.TextXAlignment = Enum.TextXAlignment.Left
eclipseSaveLbl.TextTruncate = Enum.TextTruncate.AtEnd
eclipseSaveLbl.Font = Enum.Font.Code
eclipseSaveLbl.TextSize = 11
eclipseSaveLbl.LayoutOrder = 1
eclipseSaveLbl.Parent = cardEclipse
addCorner(eclipseSaveLbl, 6)
addStroke(eclipseSaveLbl, Color3.fromRGB(130, 82, 26), 1)

local eclipseRefreshBtn, eclipseNextBtn
do
	local eclipseNavRow = Instance.new("Frame")
	eclipseNavRow.Size = UDim2.new(1, 0, 0, 28)
	eclipseNavRow.BackgroundTransparency = 1
	eclipseNavRow.LayoutOrder = 2
	eclipseNavRow.Parent = cardEclipse
	local eclipseNavLayout = Instance.new("UIListLayout")
	eclipseNavLayout.FillDirection = Enum.FillDirection.Horizontal
	eclipseNavLayout.Padding = UDim.new(0, 6)
	eclipseNavLayout.Parent = eclipseNavRow

	eclipseRefreshBtn = makeBtn(eclipseNavRow, L("btn_moon_refresh"), Color3.fromRGB(54, 60, 80), 1, 0.22, -4)
	eclipseRefreshBtn.Size = UDim2.new(0.22, -4, 1, 0)
	eclipseRefreshBtn.TextSize = 12
	eclipseNextBtn = makeBtn(eclipseNavRow, L("btn_moon_next"), Color3.fromRGB(54, 60, 80), 2, 0.78, -4)
	eclipseNextBtn.Size = UDim2.new(0.78, -4, 1, 0)
	eclipseNextBtn.TextSize = 11
end

local eclipseInjectBtn = makeBtn(cardEclipse, L("btn_eclipse_inject"), Color3.fromRGB(204, 124, 34), 3)
local eclipseBindBtn = makeBtn(cardEclipse, L("btn_eclipse_bind"), Color3.fromRGB(58, 76, 112), 4)
local eclipseHintLbl = makeSubLabel(cardEclipse, L("eclipse_hint"), 5)

local apexUI = {}
do
	local cardApex, hdrApex = makeCard(advWrap, L("sec_apex"), 2)
	-- Distinct Apex Animator Brand Styling (Electric Cyan / Deep Slate Theme)
	cardApex.BackgroundColor3 = Color3.fromRGB(14, 24, 34)
	local st = cardApex:FindFirstChildOfClass("UIStroke")
	if st then
		st.Color = Color3.fromRGB(36, 174, 236)
		st.Thickness = 1.5
	end
	hdrApex.Size = UDim2.new(1, 0, 0, 22)
	hdrApex.BackgroundTransparency = 0
	hdrApex.BackgroundColor3 = Color3.fromRGB(14, 46, 68)
	hdrApex.TextColor3 = Color3.fromRGB(96, 228, 255)
	hdrApex.TextSize = 11
	hdrApex.Text = "  ⚡  " .. L("sec_apex")
	addCorner(hdrApex, 5)
	addStroke(hdrApex, Color3.fromRGB(34, 134, 184), 1)

	apexUI.card = cardApex
	apexUI.hdr = hdrApex

	local saveLbl = Instance.new("TextLabel")
	saveLbl.Size = UDim2.new(1, 0, 0, 24)
	saveLbl.BackgroundColor3 = Color3.fromRGB(10, 18, 26)
	saveLbl.TextColor3 = Color3.fromRGB(115, 225, 255)
	saveLbl.Text = "  " .. L("apex_none")
	saveLbl.TextXAlignment = Enum.TextXAlignment.Left
	saveLbl.TextTruncate = Enum.TextTruncate.AtEnd
	saveLbl.Font = Enum.Font.Code
	saveLbl.TextSize = 11
	saveLbl.LayoutOrder = 1
	saveLbl.Parent = cardApex
	addCorner(saveLbl, 6)
	addStroke(saveLbl, Color3.fromRGB(32, 118, 160), 1)
	apexUI.saveLbl = saveLbl

	local navRow = Instance.new("Frame")
	navRow.Size = UDim2.new(1, 0, 0, 28)
	navRow.BackgroundTransparency = 1
	navRow.LayoutOrder = 2
	navRow.Parent = cardApex
	local navLayout = Instance.new("UIListLayout")
	navLayout.FillDirection = Enum.FillDirection.Horizontal
	navLayout.Padding = UDim.new(0, 6)
	navLayout.Parent = navRow

	local refreshBtn = makeBtn(navRow, L("btn_moon_refresh"), Color3.fromRGB(54, 60, 80), 1, 0.22, -4)
	refreshBtn.Size = UDim2.new(0.22, -4, 1, 0)
	refreshBtn.TextSize = 12
	apexUI.refreshBtn = refreshBtn

	local nextBtn = makeBtn(navRow, L("btn_moon_next"), Color3.fromRGB(54, 60, 80), 2, 0.78, -4)
	nextBtn.Size = UDim2.new(0.78, -4, 1, 0)
	nextBtn.TextSize = 11
	apexUI.nextBtn = nextBtn

	apexUI.injectBtn = makeBtn(cardApex, L("btn_apex_inject"), Color3.fromRGB(28, 138, 198), 3)
	apexUI.hintLbl = makeSubLabel(cardApex, L("apex_hint"), 4)
	apexUI.savesList = {}
	apexUI.saveIndex = 1
end

local phaseUI = {}
do
	local cardPhase, hdrPhase = makeCard(advWrap, L("sec_phase"), 3)
	-- Distinct Phase Animator Brand Styling (Neon Violet / Deep Indigo Theme)
	cardPhase.BackgroundColor3 = Color3.fromRGB(22, 16, 36)
	local st = cardPhase:FindFirstChildOfClass("UIStroke")
	if st then
		st.Color = Color3.fromRGB(156, 102, 255)
		st.Thickness = 1.5
	end
	hdrPhase.Size = UDim2.new(1, 0, 0, 22)
	hdrPhase.BackgroundTransparency = 0
	hdrPhase.BackgroundColor3 = Color3.fromRGB(44, 24, 78)
	hdrPhase.TextColor3 = Color3.fromRGB(212, 178, 255)
	hdrPhase.TextSize = 11
	hdrPhase.Text = "  ◈  " .. L("sec_phase")
	addCorner(hdrPhase, 5)
	addStroke(hdrPhase, Color3.fromRGB(122, 74, 214), 1)

	phaseUI.card = cardPhase
	phaseUI.hdr = hdrPhase

	local saveLbl = Instance.new("TextLabel")
	saveLbl.Size = UDim2.new(1, 0, 0, 24)
	saveLbl.BackgroundColor3 = Color3.fromRGB(14, 10, 26)
	saveLbl.TextColor3 = Color3.fromRGB(205, 172, 255)
	saveLbl.Text = "  " .. L("phase_none")
	saveLbl.TextXAlignment = Enum.TextXAlignment.Left
	saveLbl.TextTruncate = Enum.TextTruncate.AtEnd
	saveLbl.Font = Enum.Font.Code
	saveLbl.TextSize = 11
	saveLbl.LayoutOrder = 1
	saveLbl.Parent = cardPhase
	addCorner(saveLbl, 6)
	addStroke(saveLbl, Color3.fromRGB(108, 66, 196), 1)
	phaseUI.saveLbl = saveLbl

	local navRow = Instance.new("Frame")
	navRow.Size = UDim2.new(1, 0, 0, 28)
	navRow.BackgroundTransparency = 1
	navRow.LayoutOrder = 2
	navRow.Parent = cardPhase
	local navLayout = Instance.new("UIListLayout")
	navLayout.FillDirection = Enum.FillDirection.Horizontal
	navLayout.Padding = UDim.new(0, 6)
	navLayout.Parent = navRow

	local refreshBtn = makeBtn(navRow, L("btn_moon_refresh"), Color3.fromRGB(54, 60, 80), 1, 0.22, -4)
	refreshBtn.Size = UDim2.new(0.22, -4, 1, 0)
	refreshBtn.TextSize = 12
	phaseUI.refreshBtn = refreshBtn

	local nextBtn = makeBtn(navRow, L("btn_moon_next"), Color3.fromRGB(54, 60, 80), 2, 0.78, -4)
	nextBtn.Size = UDim2.new(0.78, -4, 1, 0)
	nextBtn.TextSize = 11
	phaseUI.nextBtn = nextBtn

	phaseUI.injectBtn = makeBtn(cardPhase, L("btn_phase_inject"), Color3.fromRGB(124, 68, 224), 3)
	phaseUI.bakeBtn = makeBtn(cardPhase, L("btn_phase_bake"), Color3.fromRGB(46, 138, 96), 4)
	phaseUI.hintLbl = makeSubLabel(cardPhase, L("phase_hint"), 5)
	phaseUI.savesList = {}
	phaseUI.saveIndex = 1
end

C.stylUI = {}
do
	local stylUI = C.stylUI
	local cardStyl, hdrStyl = makeCard(advWrap, L("sec_styl"), 4)
	-- Distinct Styl Animator Brand Styling (Vibrant Emerald / Mint Theme)
	cardStyl.BackgroundColor3 = Color3.fromRGB(14, 28, 24)
	local st = cardStyl:FindFirstChildOfClass("UIStroke")
	if st then
		st.Color = Color3.fromRGB(48, 212, 152)
		st.Thickness = 1.5
	end
	hdrStyl.Size = UDim2.new(1, 0, 0, 22)
	hdrStyl.BackgroundTransparency = 0
	hdrStyl.BackgroundColor3 = Color3.fromRGB(16, 56, 44)
	hdrStyl.TextColor3 = Color3.fromRGB(124, 248, 200)
	hdrStyl.TextSize = 11
	hdrStyl.Text = "  ★  " .. L("sec_styl")
	addCorner(hdrStyl, 5)
	addStroke(hdrStyl, Color3.fromRGB(36, 158, 112), 1)

	stylUI.card = cardStyl
	stylUI.hdr = hdrStyl

	local saveLbl = Instance.new("TextLabel")
	saveLbl.Size = UDim2.new(1, 0, 0, 24)
	saveLbl.BackgroundColor3 = Color3.fromRGB(10, 20, 17)
	saveLbl.TextColor3 = Color3.fromRGB(132, 242, 198)
	saveLbl.Text = "  " .. L("styl_none")
	saveLbl.TextXAlignment = Enum.TextXAlignment.Left
	saveLbl.TextTruncate = Enum.TextTruncate.AtEnd
	saveLbl.Font = Enum.Font.Code
	saveLbl.TextSize = 11
	saveLbl.LayoutOrder = 1
	saveLbl.Parent = cardStyl
	addCorner(saveLbl, 6)
	addStroke(saveLbl, Color3.fromRGB(32, 134, 96), 1)
	stylUI.saveLbl = saveLbl

	local navRow = Instance.new("Frame")
	navRow.Size = UDim2.new(1, 0, 0, 28)
	navRow.BackgroundTransparency = 1
	navRow.LayoutOrder = 2
	navRow.Parent = cardStyl
	local navLayout = Instance.new("UIListLayout")
	navLayout.FillDirection = Enum.FillDirection.Horizontal
	navLayout.Padding = UDim.new(0, 6)
	navLayout.Parent = navRow

	local refreshBtn = makeBtn(navRow, L("btn_moon_refresh"), Color3.fromRGB(54, 60, 80), 1, 0.22, -4)
	refreshBtn.Size = UDim2.new(0.22, -4, 1, 0)
	refreshBtn.TextSize = 12
	stylUI.refreshBtn = refreshBtn

	local nextBtn = makeBtn(navRow, L("btn_moon_next"), Color3.fromRGB(54, 60, 80), 2, 0.78, -4)
	nextBtn.Size = UDim2.new(0.78, -4, 1, 0)
	nextBtn.TextSize = 11
	stylUI.nextBtn = nextBtn

	stylUI.injectBtn = makeBtn(cardStyl, L("btn_styl_inject"), Color3.fromRGB(26, 158, 112), 3)
	stylUI.hintLbl = makeSubLabel(cardStyl, L("styl_hint"), 4)
	stylUI.savesList = {}
	stylUI.saveIndex = 1
end

local cardMoon, hdrMoon = makeCard(advWrap, L("sec_moon"), 5)
cardMoon.Visible = true
do
	-- Distinct Moon Animator 2 Brand Styling (Lunar Indigo / Silver-Blue Theme)
	cardMoon.BackgroundColor3 = Color3.fromRGB(16, 18, 32)
	local st = cardMoon:FindFirstChildOfClass("UIStroke")
	if st then
		st.Color = Color3.fromRGB(118, 134, 245)
		st.Thickness = 1.5
	end
	hdrMoon.Size = UDim2.new(1, 0, 0, 22)
	hdrMoon.BackgroundTransparency = 0
	hdrMoon.BackgroundColor3 = Color3.fromRGB(28, 34, 68)
	hdrMoon.TextColor3 = Color3.fromRGB(186, 198, 255)
	hdrMoon.TextSize = 11
	hdrMoon.Text = "  ☾  " .. L("sec_moon")
	addCorner(hdrMoon, 5)
	addStroke(hdrMoon, Color3.fromRGB(86, 102, 206), 1)
end

local moonSaveLbl = Instance.new("TextLabel")
moonSaveLbl.Size = UDim2.new(1, 0, 0, 24)
moonSaveLbl.BackgroundColor3 = C.input
moonSaveLbl.TextColor3 = Color3.fromRGB(185, 165, 255)
moonSaveLbl.Text = "  " .. L("moon_none")
moonSaveLbl.TextXAlignment = Enum.TextXAlignment.Left
moonSaveLbl.TextTruncate = Enum.TextTruncate.AtEnd
moonSaveLbl.Font = Enum.Font.Code
moonSaveLbl.TextSize = 11
moonSaveLbl.LayoutOrder = 1
moonSaveLbl.Parent = cardMoon
addCorner(moonSaveLbl, 6)
addStroke(moonSaveLbl, C.stroke, 1)

local moonRefreshBtn, moonNextBtn, moonNewBtn
do
	local moonNavRow = Instance.new("Frame")
	moonNavRow.Size = UDim2.new(1, 0, 0, 28)
	moonNavRow.BackgroundTransparency = 1
	moonNavRow.LayoutOrder = 2
	moonNavRow.Parent = cardMoon
	local moonNavLayout = Instance.new("UIListLayout")
	moonNavLayout.FillDirection = Enum.FillDirection.Horizontal
	moonNavLayout.Padding = UDim.new(0, 6)
	moonNavLayout.Parent = moonNavRow

	moonRefreshBtn = makeBtn(moonNavRow, L("btn_moon_refresh"), Color3.fromRGB(54, 60, 80), 1, 0.16, -4)
	moonRefreshBtn.Size = UDim2.new(0.16, -4, 1, 0)
	moonRefreshBtn.TextSize = 12
	moonNextBtn = makeBtn(moonNavRow, L("btn_moon_next"), Color3.fromRGB(54, 60, 80), 2, 0.44, -4)
	moonNextBtn.Size = UDim2.new(0.44, -4, 1, 0)
	moonNextBtn.TextSize = 11
	moonNewBtn = makeBtn(moonNavRow, L("btn_moon_new"), Color3.fromRGB(48, 96, 168), 3, 0.40, -4)
	moonNewBtn.Size = UDim2.new(0.40, -4, 1, 0)
	moonNewBtn.TextSize = 11
end

local moonChRow = Instance.new("Frame")
moonChRow.Size = UDim2.new(1, 0, 0, 26)
moonChRow.BackgroundTransparency = 1
moonChRow.LayoutOrder = 3
moonChRow.Parent = cardMoon
local moonChLayout = Instance.new("UIListLayout")
moonChLayout.FillDirection = Enum.FillDirection.Horizontal
moonChLayout.Padding = UDim.new(0, 5)
moonChLayout.Parent = moonChRow

local moonChannels = { face = true, eye = true, mouth = true, hideOrig = true }
local function makeTogglePill(parent, text, key, order, wScale)
	local b = Instance.new("TextButton")
	b.Size = UDim2.new(wScale, -4, 1, 0)
	b.Font = Enum.Font.GothamBold
	b.TextSize = 10
	b.AutoButtonColor = false
	b.LayoutOrder = order
	b.Parent = parent
	addCorner(b, 5)
	addStroke(b, C.stroke, 1)
	local function paint()
		local on = moonChannels[key]
		b.BackgroundColor3 = on and Color3.fromRGB(46, 118, 86) or C.input
		b.TextColor3 = on and Color3.new(1, 1, 1) or C.muted
		b.Text = (on and "✓ " or "") .. text
	end
	paint()
	b.MouseButton1Click:Connect(function()
		moonChannels[key] = not moonChannels[key]
		paint()
	end)
	return b, function(newText)
		text = newText
		paint()
	end
end

local _, setChFaceTxt = makeTogglePill(moonChRow, L("ch_face"), "face", 1, 0.22)
local _, setChEyeTxt = makeTogglePill(moonChRow, L("ch_eye"), "eye", 2, 0.22)
local _, setChMouthTxt = makeTogglePill(moonChRow, L("ch_mouth"), "mouth", 3, 0.24)
local _, setChOrigTxt = makeTogglePill(moonChRow, L("ch_hide_orig"), "hideOrig", 4, 0.32)

local moonInjectBtn = makeBtn(cardMoon, L("btn_moon_inject"), C.purple, 4)
C.moonSaveBakeBtn = makeBtn(cardMoon, L("btn_moon_save_bake"), Color3.fromRGB(46, 138, 96), 5)
local moonHintLbl = makeSubLabel(cardMoon, L("moon_hint"), 6)

local cardExport, hdrExport = makeCard(advWrap, L("sec_export"), 6)
local mergeKfsBtn = makeBtn(cardExport, L("btn_merge_kfs"), C.amber, 1)
local saveModBtn = makeBtn(cardExport, L("btn_save_mod"), C.purple, 2)
local makeScriptBtn = makeBtn(cardExport, L("btn_make_script"), Color3.fromRGB(45, 98, 178), 3)

-- ============================================================================
-- TAB 2 CARD: FACEPACK PNG EXPORTER
-- ============================================================================
local cardPng, hdrPng = makeCard(pageExport, L("sec_png"), 1)
local expHintLbl = makeSubLabel(cardPng, L("exp_hint"), 1)

local pngUI = { keepSubfolders = false }
;(function()
	local bridgeRow = Instance.new("Frame")
	bridgeRow.Size = UDim2.new(1, 0, 0, 28)
	bridgeRow.BackgroundColor3 = C.input
	bridgeRow.LayoutOrder = 2
	bridgeRow.Parent = cardPng
	addCorner(bridgeRow, 6)
	local bridgeRowStroke = addStroke(bridgeRow, C.stroke, 1)
	addPadding(bridgeRow, 8, 4, 3, 3)

	local bridgeStatusLbl = Instance.new("TextLabel")
	bridgeStatusLbl.Size = UDim2.new(1, -76, 1, 0)
	bridgeStatusLbl.BackgroundTransparency = 1
	bridgeStatusLbl.Text = L("bridge_offline")
	bridgeStatusLbl.TextColor3 = C.muted
	bridgeStatusLbl.TextXAlignment = Enum.TextXAlignment.Left
	bridgeStatusLbl.TextTruncate = Enum.TextTruncate.AtEnd
	bridgeStatusLbl.Font = Enum.Font.GothamBold
	bridgeStatusLbl.TextSize = 10
	bridgeStatusLbl.Parent = bridgeRow
	pngUI.bridgeStatusLbl = bridgeStatusLbl

	local bridgeCheckBtn = Instance.new("TextButton")
	bridgeCheckBtn.Size = UDim2.fromOffset(70, 20)
	bridgeCheckBtn.Position = UDim2.new(1, -70, 0.5, -10)
	bridgeCheckBtn.BackgroundColor3 = C.tabIdle
	bridgeCheckBtn.TextColor3 = C.text
	bridgeCheckBtn.Text = L("btn_bridge_check")
	bridgeCheckBtn.Font = Enum.Font.GothamBold
	bridgeCheckBtn.TextSize = 10
	bridgeCheckBtn.AutoButtonColor = false
	bridgeCheckBtn.Parent = bridgeRow
	addCorner(bridgeCheckBtn, 5)
	addStroke(bridgeCheckBtn, C.stroke, 1)
	bridgeCheckBtn.MouseEnter:Connect(function() bridgeCheckBtn.BackgroundColor3 = brighten(C.tabIdle, 0.08) end)
	bridgeCheckBtn.MouseLeave:Connect(function() bridgeCheckBtn.BackgroundColor3 = C.tabIdle end)
	pngUI.bridgeCheckBtn = bridgeCheckBtn

	local bridgeGuideLbl = makeSubLabel(cardPng, L("bridge_guide"), 3)
	bridgeGuideLbl.TextSize = 10
	pngUI.bridgeGuideLbl = bridgeGuideLbl

	local btn = makeBtn(cardPng, L("keep_sub_off"), C.tabIdle, 4)
	btn.Size = UDim2.new(1, 0, 0, 26)
	btn.TextSize = 11
	pngUI.keepSubBtn = btn
	pngUI.updateKeepSubBtn = function()
		btn.Text = pngUI.keepSubfolders and L("keep_sub_on") or L("keep_sub_off")
		btn.BackgroundColor3 = pngUI.keepSubfolders and C.blue or C.tabIdle
	end
	btn.MouseButton1Click:Connect(function()
		pngUI.keepSubfolders = not pngUI.keepSubfolders
		pngUI.updateKeepSubBtn()
	end)

	pngUI.scanBtn = makeBtn(cardPng, L("btn_scan"), C.blue, 5)
	pngUI.exportBtn = makeBtn(cardPng, L("btn_export"), C.green, 6)

	local expWrap = Instance.new("Frame")
	expWrap.Size = UDim2.new(1, 0, 0, 195)
	expWrap.BackgroundColor3 = C.input
	expWrap.LayoutOrder = 7
	expWrap.Parent = cardPng

	local function checkBridgeHealthAsync()
		bridgeStatusLbl.Text = L("bridge_checking")
		bridgeStatusLbl.TextColor3 = C.amber
		bridgeRowStroke.Color = C.amber
		task.spawn(function()
			local ok, err = pcall(function()
				return HttpService:GetAsync(BRIDGE_HEALTH_URL, true)
			end)
			if ok then
				bridgeStatusLbl.Text = L("bridge_online")
				bridgeStatusLbl.TextColor3 = Color3.fromRGB(130, 235, 175)
				bridgeRowStroke.Color = C.green
			else
				local es = tostring(err or ""):lower()
				if es:find("denied") or es:find("permission") or es:find("not allowed") or es:find("http requests are not enabled") then
					bridgeStatusLbl.Text = "• HTTP Permission Required — Allow 'localhost' in Manage Plugins"
				else
					bridgeStatusLbl.Text = L("bridge_offline")
				end
				bridgeStatusLbl.TextColor3 = Color3.fromRGB(255, 145, 145)
				bridgeRowStroke.Color = C.stroke
			end
		end)
	end

	bridgeCheckBtn.MouseButton1Click:Connect(checkBridgeHealthAsync)
	tabExportBtn.MouseButton1Click:Connect(checkBridgeHealthAsync)
	addCorner(expWrap, 7)
	addStroke(expWrap, C.stroke, 1)
	addPadding(expWrap, 8, 8, 6, 6)

	local expPreview = Instance.new("TextBox")
	expPreview.Size = UDim2.fromScale(1, 1)
	expPreview.BackgroundTransparency = 1
	expPreview.TextColor3 = Color3.fromRGB(195, 210, 230)
	expPreview.TextXAlignment = Enum.TextXAlignment.Left
	expPreview.TextYAlignment = Enum.TextYAlignment.Top
	expPreview.MultiLine = true
	expPreview.ClearTextOnFocus = false
	expPreview.TextEditable = false
	expPreview.TextWrapped = true
	expPreview.Font = Enum.Font.Code
	expPreview.TextSize = 11
	expPreview.Text = L("exp_ph")
	expPreview.Parent = expWrap
	pngUI.expPreview = expPreview
end)()

local boundBodyKfs = nil

local function updateBoundKfsLabel()
	if boundBodyKfs and boundBodyKfs.Parent then
		boundKfsLbl.Text = "  " .. string.format(L("kfs_bound"), boundBodyKfs.Name, #boundBodyKfs:GetKeyframes())
		boundKfsLbl.TextColor3 = Color3.fromRGB(130, 235, 175)
		pillBodyLbl.Text = string.format(L("pill_body_ok"), boundBodyKfs.Name)
		pillBodyLbl.TextColor3 = Color3.fromRGB(130, 235, 175)
		pillBodyStroke.Color = C.green
	else
		boundBodyKfs = nil
		boundKfsLbl.Text = "  " .. L("kfs_none")
		boundKfsLbl.TextColor3 = Color3.fromRGB(165, 200, 255)
		pillBodyLbl.Text = L("pill_body_auto")
		pillBodyLbl.TextColor3 = C.muted
		pillBodyStroke.Color = C.stroke
	end
end

local ensurePluginExtraLayersFromData
local tryAutoSyncExtraLayersFromJson

local function updateLiveJsonFeedback()
	if C.savedJsonPill then
		if C.activeSavedPackName and C.activeSavedPackName ~= "" then
			C.savedJsonPill.Text = "📦 Saved JSON: " .. tostring(C.activeSavedPackName)
			C.savedJsonPill.BackgroundColor3 = Color3.fromRGB(48, 34, 16)
			C.savedJsonPill.TextColor3 = Color3.fromRGB(255, 206, 110)
			local st = C.savedJsonPill:FindFirstChildOfClass("UIStroke")
			if st then st.Color = Color3.fromRGB(165, 112, 36) end
			C.savedJsonPill.Visible = true
			jsonLiveBadge.Size = UDim2.new(0.52, -74, 1, 0)
		elseif C.livePulledLabel and C.livePulledLabel ~= "" then
			C.savedJsonPill.Text = "⚡ " .. tostring(C.livePulledLabel)
			C.savedJsonPill.BackgroundColor3 = Color3.fromRGB(18, 40, 56)
			C.savedJsonPill.TextColor3 = Color3.fromRGB(122, 232, 255)
			local st = C.savedJsonPill:FindFirstChildOfClass("UIStroke")
			if st then st.Color = Color3.fromRGB(46, 152, 212) end
			C.savedJsonPill.Visible = true
			jsonLiveBadge.Size = UDim2.new(0.52, -74, 1, 0)
		else
			C.savedJsonPill.Visible = false
			jsonLiveBadge.Size = UDim2.new(1, -68, 1, 0)
		end
	end
	local txt = jsonInput.Text or ""
	local trimmed = txt:match("^%s*(.-)%s*$") or ""
	if trimmed == "" then
		pillJsonLbl.Text = L("pill_json_none")
		pillJsonLbl.TextColor3 = C.muted
		pillJsonStroke.Color = C.stroke
		jsonLiveBadge.Text = L("pill_json_none")
		jsonLiveBadge.TextColor3 = C.muted
		jsonWrapStroke.Color = C.stroke
		return
	end
	if trimmed:sub(1, 10) == "-- [FILE] " then
		pillJsonLbl.Text = L("pill_json_file")
		pillJsonLbl.TextColor3 = Color3.fromRGB(130, 235, 175)
		pillJsonStroke.Color = C.green
		jsonLiveBadge.Text = L("pill_json_file")
		jsonLiveBadge.TextColor3 = Color3.fromRGB(130, 235, 175)
		jsonWrapStroke.Color = C.green
		return
	end
	local ok, decoded = pcall(function() return HttpService:JSONDecode(trimmed) end)
	if ok and type(decoded) == "table" then
		local dur = tonumber(decoded.duration_sec) or 0
		local fps = tonumber(decoded.fps) or 30
		local fpsDisp = math.floor(fps * 10 + 0.5) / 10
		local frames = tonumber(decoded.duration_ticks) or math.floor(dur * fps)
		local msg = string.format(L("pill_json_ok"), dur, fpsDisp, frames)
		local fxCnt = tonumber(decoded.extra_layer_count) or (type(decoded.extra_layers) == "table" and #decoded.extra_layers or 0)
		if fxCnt > 0 then
			msg = msg .. string.format(" · %d FX", fxCnt)
		end
		pillJsonLbl.Text = msg
		pillJsonLbl.TextColor3 = Color3.fromRGB(130, 235, 175)
		pillJsonStroke.Color = C.green
		jsonLiveBadge.Text = msg
		jsonLiveBadge.TextColor3 = Color3.fromRGB(130, 235, 175)
		jsonWrapStroke.Color = C.green
		if tryAutoSyncExtraLayersFromJson then
			tryAutoSyncExtraLayersFromJson(decoded)
		end
	else
		pillJsonLbl.Text = L("pill_json_err")
		pillJsonLbl.TextColor3 = Color3.fromRGB(255, 145, 145)
		pillJsonStroke.Color = C.red
		jsonLiveBadge.Text = L("pill_json_err")
		jsonLiveBadge.TextColor3 = Color3.fromRGB(255, 145, 145)
		jsonWrapStroke.Color = C.red
	end
end

local function updateLiveRigFeedback()
	local sel = Selection:Get()
	local foundHead, foundModel = nil, nil
	for _, obj in ipairs(sel) do
		if obj:IsA("BasePart") and obj.Name == "Head" then
			foundHead, foundModel = obj, obj.Parent
			break
		end
		local cur = obj
		while cur and cur ~= workspace and cur ~= game do
			if cur:IsA("Model") then
				local h = cur:FindFirstChild("Head")
				if h and h:IsA("BasePart") then
					foundHead, foundModel = h, cur
					break
				end
			end
			cur = cur.Parent
		end
		if foundHead then break end
	end
	if foundHead then
		local rigName = (foundModel and foundModel.Name) or foundHead.Name
		local setupMode = foundHead:GetAttribute("FaceAnim_SetupMode")
		if setupMode then
			local shortMode = (setupMode == "MOTOR6D") and "M6D" or "Decal"
			pillRigLbl.Text = string.format(L("pill_rig_ready"), rigName, shortMode)
			pillRigLbl.TextColor3 = Color3.fromRGB(130, 235, 175)
			pillRigStroke.Color = C.green
		else
			pillRigLbl.Text = string.format(L("pill_rig_unsetup"), rigName)
			pillRigLbl.TextColor3 = Color3.fromRGB(255, 210, 125)
			pillRigStroke.Color = C.amber
		end
	else
		pillRigLbl.Text = L("pill_rig_none")
		pillRigLbl.TextColor3 = C.muted
		pillRigStroke.Color = C.stroke
	end
end

jsonInput:GetPropertyChangedSignal("Text"):Connect(updateLiveJsonFeedback)
clearJsonBtn.MouseButton1Click:Connect(function()
	if C.livePulledLabel and C.livePulledLabel ~= "" then
		-- Clear pulled Body/Face and restore whatever JSON was in the box before pulling!
		local prevJson = C.prePullJsonBackup or ""
		C.livePulledLabel = nil
		C.livePulledMode = nil
		C.prePullJsonBackup = nil
		boundBodyKfs = nil
		C.includeBodyInInject = false
		if updateBoundKfsLabel then updateBoundKfsLabel() end
		if C.refreshBodyInjectToggleUI then C.refreshBodyInjectToggleUI() end
		if C.liveBridge and C.liveBridge.statusLbl then
			C.liveBridge.statusLbl.Text = L("lb_idle")
			C.liveBridge.statusLbl.TextColor3 = C.muted
		end
		jsonInput.Text = prevJson
		updateLiveJsonFeedback()
		return
	end
	C.activeSavedPackName = nil
	C.savedPackJsonBackup = nil
	C.prePullJsonBackup = nil
	jsonInput.Text = ""
	boundBodyKfs = nil
	C.includeBodyInInject = false
	if updateBoundKfsLabel then updateBoundKfsLabel() end
	if C.refreshBodyInjectToggleUI then C.refreshBodyInjectToggleUI() end
	if C.liveBridge and C.liveBridge.statusLbl then
		C.liveBridge.statusLbl.Text = L("lb_idle")
		C.liveBridge.statusLbl.TextColor3 = C.muted
	end
	updateLiveJsonFeedback()
end)
Selection.SelectionChanged:Connect(updateLiveRigFeedback)
task.defer(function()
	updateLiveRigFeedback()
	updateLiveJsonFeedback()
end)

local eclipseSavesList = {}
local eclipseSaveIndex = 1

local function getEclipseSavesContainer()
	local root = ServerStorage:FindFirstChild("Eclipse Animator Saves")
	if not root then return nil end
	return root:FindFirstChild("EclipseAnimator_Saves") or root
end

local function getSelectedEclipseSave()
	if #eclipseSavesList == 0 then return nil end
	if eclipseSaveIndex < 1 or eclipseSaveIndex > #eclipseSavesList then eclipseSaveIndex = 1 end
	local s = eclipseSavesList[eclipseSaveIndex]
	if s and s.Parent then return s end
	return nil
end

-- === SMART SAVE FPS PEEK & FPS MISMATCH GUARD MODAL (v5.48) ===
do
	local apexFpsCache = setmetatable({}, { __mode = "k" })

	function C.peekSaveFps(kind, saveObj)
		if not saveObj then return nil end
		local function normFps(v)
			local n = tonumber(v)
			if n and n >= 1 and n <= 240 then
				return math.floor(n * 10 + 0.5) / 10
			end
			return nil
		end
		if kind == "Eclipse" then
			return normFps(saveObj:GetAttribute("FPS")) or 60
		elseif kind == "Apex" then
			local raw = saveObj:GetAttribute("Apex_Save")
			if type(raw) == "string" and #raw > 0 then
				local cached = apexFpsCache[saveObj]
				if cached and cached.len == #raw and cached.head == string.sub(raw, 1, 24) then
					return cached.fps
				end
				local fpsVal = nil
				if C.decodeApexSavePayload then
					local payload = C.decodeApexSavePayload(raw)
					if type(payload) == "table" then
						fpsVal = normFps(payload.fps)
					end
				else
					local m = string.match(raw, '"fps"%s*:%s*(%d+%.?%d*)')
					fpsVal = normFps(m)
				end
				fpsVal = fpsVal or 60
				apexFpsCache[saveObj] = { len = #raw, head = string.sub(raw, 1, 24), fps = fpsVal }
				return fpsVal
			end
			return 60
		elseif kind == "Phase" then
			local targetCont = saveObj
			local dVal = saveObj:FindFirstChild("Data")
			if dVal and dVal:IsA("StringValue") and dVal.Value == "__PHASE_ANIMATOR_SAVE_JOURNAL_V1__" then
				local jf = saveObj:FindFirstChild("_PhaseSaveJournalV1")
				local activeName = tostring(saveObj:GetAttribute("PhaseAnimatorActiveRevision") or "")
				local rev = (jf and activeName ~= "") and jf:FindFirstChild(activeName) or nil
				if rev then targetCont = rev; dVal = rev:FindFirstChild("Data") end
			end
			local sampleStr = nil
			if dVal and dVal:IsA("StringValue") then
				if dVal.Value == "__PHASE_ANIMATOR_CHUNKED_V2__" or dVal:GetAttribute("Chunked") == true then
					local cf = targetCont:FindFirstChild("DataChunks")
					if cf then
						local c1 = cf:FindFirstChild("0001") or cf:FindFirstChild("1")
						if c1 and c1:IsA("StringValue") then sampleStr = string.sub(c1.Value, 1, 4096) end
					end
				else
					sampleStr = string.sub(dVal.Value, 1, 4096)
				end
			end
			if sampleStr then
				local m = string.match(sampleStr, '"f"%s*:%s*(%d+%.?%d*)')
				local n = normFps(m)
				if n then return n end
			end
			return 60
		elseif kind == "Styl" then
			local attrFps = normFps(saveObj:GetAttribute("Fps") or saveObj:GetAttribute("FPS"))
			if attrFps then return attrFps end
			local d1 = saveObj:FindFirstChild("Data_1")
			if d1 and d1:IsA("StringValue") then
				local m = string.match(string.sub(d1.Value, 1, 4096), '"fps"%s*:%s*(%d+%.?%d*)')
				local n = normFps(m)
				if n then return n end
			end
			return 60
		elseif kind == "Moon" then
			if saveObj:IsA("StringValue") and type(saveObj.Value) == "string" then
				local m = string.match(string.sub(saveObj.Value, 1, 2048), '"FPS"%s*:%s*(%d+%.?%d*)')
				local n = normFps(m)
				if n then return n end
			end
			return 60
		end
		return nil
	end

	-- Floating modal overlay inside root
	local backdrop = Instance.new("TextButton")
	backdrop.Name = "FPSMismatchBackdrop"
	backdrop.Size = UDim2.fromScale(1, 1)
	backdrop.BackgroundColor3 = Color3.fromRGB(6, 7, 11)
	backdrop.BackgroundTransparency = 0.35
	backdrop.Text = ""
	backdrop.AutoButtonColor = false
	backdrop.Visible = false
	backdrop.ZIndex = 88
	backdrop.Parent = root

	local modal = Instance.new("Frame")
	modal.Name = "FPSMismatchModal"
	modal.AnchorPoint = Vector2.new(0.5, 0.5)
	modal.Position = UDim2.fromScale(0.5, 0.5)
	modal.Size = UDim2.new(1, -28, 0, 232)
	modal.BackgroundColor3 = Color3.fromRGB(20, 23, 32)
	modal.BorderSizePixel = 0
	modal.ZIndex = 90
	modal.Parent = backdrop
	addCorner(modal, 10)
	addStroke(modal, Color3.fromRGB(245, 175, 55), 1.5)
	local mPad = Instance.new("UIPadding")
	mPad.PaddingTop = UDim.new(0, 12)
	mPad.PaddingBottom = UDim.new(0, 12)
	mPad.PaddingLeft = UDim.new(0, 14)
	mPad.PaddingRight = UDim.new(0, 14)
	mPad.Parent = modal

	local mTitle = Instance.new("TextLabel")
	mTitle.Size = UDim2.new(1, 0, 0, 22)
	mTitle.BackgroundTransparency = 1
	mTitle.Font = Enum.Font.GothamBold
	mTitle.TextSize = 13
	mTitle.TextColor3 = Color3.fromRGB(255, 206, 105)
	mTitle.TextXAlignment = Enum.TextXAlignment.Left
	mTitle.Text = L("fps_mm_title")
	mTitle.ZIndex = 91
	mTitle.Parent = modal

	local mBody = Instance.new("TextLabel")
	mBody.Position = UDim2.fromOffset(0, 26)
	mBody.Size = UDim2.new(1, 0, 0, 68)
	mBody.BackgroundTransparency = 1
	mBody.Font = Enum.Font.Gotham
	mBody.TextSize = 11
	mBody.TextColor3 = Color3.fromRGB(218, 224, 238)
	mBody.TextWrapped = true
	mBody.TextXAlignment = Enum.TextXAlignment.Left
	mBody.TextYAlignment = Enum.TextYAlignment.Top
	mBody.Text = ""
	mBody.ZIndex = 91
	mBody.Parent = modal

	local mErr = Instance.new("TextLabel")
	mErr.Position = UDim2.fromOffset(0, 96)
	mErr.Size = UDim2.new(1, 0, 0, 18)
	mErr.BackgroundTransparency = 1
	mErr.Font = Enum.Font.Code
	mErr.TextSize = 10
	mErr.TextColor3 = Color3.fromRGB(255, 130, 130)
	mErr.TextXAlignment = Enum.TextXAlignment.Left
	mErr.TextTruncate = Enum.TextTruncate.AtEnd
	mErr.Text = ""
	mErr.ZIndex = 91
	mErr.Parent = modal

	local function makeModalBtn(yOff, bg)
		local b = Instance.new("TextButton")
		b.Position = UDim2.fromOffset(0, yOff)
		b.Size = UDim2.new(1, 0, 0, 28)
		b.BackgroundColor3 = bg
		b.TextColor3 = Color3.fromRGB(245, 248, 255)
		b.Font = Enum.Font.GothamBold
		b.TextSize = 11
		b.AutoButtonColor = true
		b.ZIndex = 91
		b.Parent = modal
		addCorner(b, 6)
		return b
	end

	local btnRepull = makeModalBtn(118, Color3.fromRGB(26, 136, 206))
	local btnAsIs = makeModalBtn(151, Color3.fromRGB(46, 138, 86))
	local btnCancel = makeModalBtn(184, Color3.fromRGB(52, 56, 70))

	local pending = nil
	local busy = false

	local function closeModal()
		busy = false
		pending = nil
		mErr.Text = ""
		backdrop.Visible = false
	end

	btnCancel.MouseButton1Click:Connect(function()
		if busy then return end
		closeModal()
	end)

	btnAsIs.MouseButton1Click:Connect(function()
		if busy or not pending then return end
		local fn = pending.runFn
		closeModal()
		if fn then fn() end
	end)

	btnRepull.MouseButton1Click:Connect(function()
		if busy or not pending then return end
		if not (C.liveBridge and C.liveBridge.pull) then
			mErr.Text = "Live Bridge handler unavailable."
			return
		end
		busy = true
		local targetFps = pending.saveFps
		local fn = pending.runFn
		local pullMode = (C.livePulledMode == "body_face" or (C.includeBodyInInject and boundBodyKfs ~= nil)) and "body_face" or "face"
		mErr.TextColor3 = Color3.fromRGB(255, 215, 115)
		mErr.Text = string.format(L("fps_mm_pulling"), targetFps)
		task.spawn(function()
			local okPull, errMsg = C.liveBridge.pull(pullMode, targetFps)
			if okPull then
				closeModal()
				if fn then fn() end
			else
				busy = false
				mErr.TextColor3 = Color3.fromRGB(255, 125, 125)
				mErr.Text = "Bridge: " .. tostring(errMsg or L("lb_err_conn"))
			end
		end)
	end)

	C.fpsGuard = {
		checkAndRun = function(animatorName, saveName, saveFps, runInjectFn)
			local targetFps = tonumber(saveFps)
			if not targetFps or targetFps <= 0 then
				runInjectFn()
				return
			end
			local data = C.loadFaceData and C.loadFaceData() or nil
			local jsonFps = data and tonumber(data.fps) or nil
			if not jsonFps or jsonFps <= 0 or math.abs(jsonFps - targetFps) <= 0.1 then
				runInjectFn()
				return
			end
			local jDisp = math.floor(jsonFps * 10 + 0.5) / 10
			local sDisp = math.floor(targetFps * 10 + 0.5) / 10
			pending = { saveFps = sDisp, runFn = runInjectFn }
			mTitle.Text = L("fps_mm_title")
			mBody.Text = string.format(L("fps_mm_body"), jDisp, tostring(animatorName), tostring(saveName), sDisp, sDisp)
			mErr.Text = ""
			btnRepull.Text = string.format(L("fps_mm_repull"), sDisp)
			btnAsIs.Text = string.format(L("fps_mm_asis"), jDisp)
			btnCancel.Text = L("fps_mm_cancel")
			backdrop.Visible = true
		end,
	}
end

local function refreshEclipseSaves(preferredSave)
	table.clear(eclipseSavesList)
	local container = getEclipseSavesContainer()
	if container then
		for _, ch in ipairs(container:GetChildren()) do
			if ch:IsA("Folder") and ch:FindFirstChild("Rigs") then
				table.insert(eclipseSavesList, ch)
			end
		end
	end
	table.sort(eclipseSavesList, function(a, b) return a.Name < b.Name end)
	if preferredSave then
		for i, s in ipairs(eclipseSavesList) do
			if s == preferredSave then
				eclipseSaveIndex = i
				break
			end
		end
	end
	local cur = getSelectedEclipseSave()
	if cur then
		local sFps = C.peekSaveFps and C.peekSaveFps("Eclipse", cur) or nil
		local fpsTag = sFps and string.format(" [%g FPS]", sFps) or ""
		eclipseSaveLbl.Text = "  " .. string.format(L("eclipse_sel"), cur.Name, eclipseSaveIndex, #eclipseSavesList) .. fpsTag
		eclipseSaveLbl.TextColor3 = Color3.fromRGB(255, 210, 125)
	else
		eclipseSaveLbl.Text = "  " .. L("eclipse_none")
		eclipseSaveLbl.TextColor3 = C.muted
	end
end

function apexUI.getSelectedSave()
	local list = apexUI.savesList
	if #list == 0 then return nil end
	if apexUI.saveIndex < 1 or apexUI.saveIndex > #list then apexUI.saveIndex = 1 end
	local s = list[apexUI.saveIndex]
	if s and s.Parent and s.Parent.Parent then return s end
	return nil
end

function apexUI.refreshSaves(preferredSave)
	local list = apexUI.savesList
	table.clear(list)
	local seen = {}
	local function scanFolder(savesFolder)
		if not savesFolder or not savesFolder:IsA("Folder") then return end
		for _, ch in ipairs(savesFolder:GetChildren()) do
			if ch:IsA("Configuration") and type(ch:GetAttribute("Apex_Save")) == "string" and not seen[ch] then
				seen[ch] = true
				table.insert(list, ch)
			end
		end
	end
	for _, desc in ipairs(workspace:GetDescendants()) do
		if desc.Name == "__ApexAnimatorSaves" and desc:IsA("Folder") then
			scanFolder(desc)
		end
	end
	table.sort(list, function(a, b)
		local rA = (a.Parent and a.Parent.Parent and a.Parent.Parent.Name) or ""
		local rB = (b.Parent and b.Parent.Parent and b.Parent.Parent.Name) or ""
		if rA ~= rB then return rA < rB end
		return a.Name < b.Name
	end)
	if preferredSave then
		for i, s in ipairs(list) do
			if s == preferredSave then
				apexUI.saveIndex = i
				break
			end
		end
	end
	local cur = apexUI.getSelectedSave()
	if cur then
		local rigName = (cur.Parent and cur.Parent.Parent and cur.Parent.Parent.Name) or "Rig"
		local sFps = C.peekSaveFps and C.peekSaveFps("Apex", cur) or nil
		local fpsTag = sFps and string.format(" [%g FPS]", sFps) or ""
		apexUI.saveLbl.Text = "  " .. string.format(L("apex_sel"), rigName, cur.Name, apexUI.saveIndex, #list) .. fpsTag
		apexUI.saveLbl.TextColor3 = Color3.fromRGB(115, 225, 255)
	else
		apexUI.saveLbl.Text = "  " .. L("apex_none")
		apexUI.saveLbl.TextColor3 = C.muted
	end
end

function phaseUI.getSelectedSave()
	local list = phaseUI.savesList
	if #list == 0 then return nil end
	if phaseUI.saveIndex < 1 or phaseUI.saveIndex > #list then phaseUI.saveIndex = 1 end
	local s = list[phaseUI.saveIndex]
	if s and s.Parent then return s end
	return nil
end

function phaseUI.refreshSaves(preferredSave)
	local list = phaseUI.savesList
	table.clear(list)
	local savesFolder = ServerStorage:FindFirstChild("PhaseAnimatorSaves")
	if savesFolder and savesFolder:IsA("Folder") then
		for _, ch in ipairs(savesFolder:GetChildren()) do
			if ch:IsA("Folder") and ch:GetAttribute("PhaseAnimatorFile") == true then
				local dv = ch:FindFirstChild("Data")
				if dv and dv:IsA("StringValue") then
					table.insert(list, ch)
				end
			end
		end
	end
	table.sort(list, function(a, b) return a.Name < b.Name end)
	if preferredSave then
		for i, s in ipairs(list) do
			if s == preferredSave then
				phaseUI.saveIndex = i
				break
			end
		end
	end
	local cur = phaseUI.getSelectedSave()
	if cur then
		local sFps = C.peekSaveFps and C.peekSaveFps("Phase", cur) or nil
		local fpsTag = sFps and string.format(" [%g FPS]", sFps) or ""
		phaseUI.saveLbl.Text = "  " .. string.format(L("phase_sel"), cur.Name, phaseUI.saveIndex, #list) .. fpsTag
		phaseUI.saveLbl.TextColor3 = Color3.fromRGB(205, 172, 255)
	else
		phaseUI.saveLbl.Text = "  " .. L("phase_none")
		phaseUI.saveLbl.TextColor3 = C.muted
	end
end

do
	local stylUI = C.stylUI
	function stylUI.getSelectedSave()
		local list = stylUI.savesList
		if #list == 0 then return nil end
		if stylUI.saveIndex < 1 or stylUI.saveIndex > #list then stylUI.saveIndex = 1 end
		local s = list[stylUI.saveIndex]
		if s and s.Parent then return s end
		return nil
	end

	function stylUI.refreshSaves(preferredSave)
		local list = stylUI.savesList
		table.clear(list)
		local root = ServerStorage:FindFirstChild("StylAnimator")
		local sub = root and root:FindFirstChild("Rig Animations")
		if sub and sub:IsA("Folder") then
			for _, ch in ipairs(sub:GetChildren()) do
				if ch:IsA("Folder") and ch:FindFirstChild("Data_1") then
					table.insert(list, ch)
				end
			end
		end
		table.sort(list, function(a, b) return a.Name < b.Name end)
		if preferredSave then
			for i, s in ipairs(list) do
				if s == preferredSave then
					stylUI.saveIndex = i
					break
				end
			end
		end
		local cur = stylUI.getSelectedSave()
		if cur then
			local sFps = C.peekSaveFps and C.peekSaveFps("Styl", cur) or nil
			local fpsTag = sFps and string.format(" [%g FPS]", sFps) or ""
			stylUI.saveLbl.Text = "  " .. string.format(L("styl_sel"), cur.Name, stylUI.saveIndex, #list) .. fpsTag
			stylUI.saveLbl.TextColor3 = Color3.fromRGB(132, 242, 198)
		else
			stylUI.saveLbl.Text = "  " .. L("styl_none")
			stylUI.saveLbl.TextColor3 = C.muted
		end
	end
end

local moonSavesList = {}
local moonSaveIndex = 1

local function getSelectedMoonSave()
	if #moonSavesList == 0 then return nil end
	if moonSaveIndex < 1 or moonSaveIndex > #moonSavesList then moonSaveIndex = 1 end
	local s = moonSavesList[moonSaveIndex]
	if s and s.Parent then return s end
	return nil
end

local function getAllMoonSavesFolders()
	local folders = {}
	for _, ch in ipairs(ServerStorage:GetChildren()) do
		if ch.Name == "MoonAnimator2Saves" and ch:IsA("Folder") then
			table.insert(folders, ch)
		end
	end
	return folders
end

local function getActiveMoonSavesFolder()
	-- Prefer the newest MoonAnimator2Saves folder (owned by Moon Animator 2 itself!)
	local folders = getAllMoonSavesFolders()
	if #folders == 0 then return nil end
	return folders[#folders]
end

local function refreshMoonSaves(preferredSave)
	table.clear(moonSavesList)
	local folders = getAllMoonSavesFolders()
	for _, folder in ipairs(folders) do
		for _, ch in ipairs(folder:GetChildren()) do
			if ch:IsA("StringValue") then
				table.insert(moonSavesList, ch)
			end
		end
	end
	table.sort(moonSavesList, function(a, b) return a.Name < b.Name end)
	if preferredSave then
		for i, s in ipairs(moonSavesList) do
			if s == preferredSave then
				moonSaveIndex = i
				break
			end
		end
	end
	local cur = getSelectedMoonSave()
	if cur then
		local sFps = C.peekSaveFps and C.peekSaveFps("Moon", cur) or nil
		local fpsTag = sFps and string.format(" [%g FPS]", sFps) or ""
		moonSaveLbl.Text = "  " .. string.format(L("moon_sel"), cur.Name, moonSaveIndex, #moonSavesList) .. fpsTag
		moonSaveLbl.TextColor3 = Color3.fromRGB(190, 170, 255)
	else
		moonSaveLbl.Text = "  " .. L("moon_none")
		moonSaveLbl.TextColor3 = C.muted
	end
end

local function refreshLanguageUI()
	langBtn.Text = currentLang == "TR" and "TR / EN" or "EN / TR"
	tabAnimBtn.Text = L("tab_anim")
	tabExportBtn.Text = L("tab_export")
	hdrSetup.Text = L("sec_setup")
	hdrJson.Text = L("sec_json")
	hdrEclipse.Text = "  ☀  " .. L("sec_eclipse")
	apexUI.hdr.Text = "  ⚡  " .. L("sec_apex")
	phaseUI.hdr.Text = "  ◈  " .. L("sec_phase")
	C.stylUI.hdr.Text = "  ★  " .. L("sec_styl")
	hdrMoon.Text = "  ☾  " .. L("sec_moon")
	hdrMerge.Text = L("sec_merge")
	hdrExport.Text = L("sec_export")
	hdrPng.Text = L("sec_png")
	cutsceneNameInput.PlaceholderText = L("cutscene_name_ph")
	eclipseRefreshBtn.Text = L("btn_moon_refresh")
	eclipseNextBtn.Text = L("btn_moon_next")
	eclipseInjectBtn.Text = L("btn_eclipse_inject")
	eclipseBindBtn.Text = L("btn_eclipse_bind")
	eclipseHintLbl.Text = L("eclipse_hint")
	apexUI.refreshBtn.Text = L("btn_moon_refresh")
	apexUI.nextBtn.Text = L("btn_moon_next")
	apexUI.injectBtn.Text = L("btn_apex_inject")
	apexUI.hintLbl.Text = L("apex_hint")
	phaseUI.refreshBtn.Text = L("btn_moon_refresh")
	phaseUI.nextBtn.Text = L("btn_moon_next")
	phaseUI.injectBtn.Text = L("btn_phase_inject")
	if phaseUI.bakeBtn then phaseUI.bakeBtn.Text = L("btn_phase_bake") end
	phaseUI.hintLbl.Text = L("phase_hint")
	C.stylUI.refreshBtn.Text = L("btn_moon_refresh")
	C.stylUI.nextBtn.Text = L("btn_moon_next")
	C.stylUI.injectBtn.Text = L("btn_styl_inject")
	C.stylUI.hintLbl.Text = L("styl_hint")
	animHintLbl.Text = L("anim_hint")
	modeCleanBtn.Text = L("mode_clean")
	modeMotorBtn.Text = L("mode_motor")
	refreshSetupModeUI()
	setupRigBtn.Text = L("btn_setup")
	clearJsonBtn.Text = L("btn_clear_json")
	jsonInput.PlaceholderText = L("json_ph")
	playBtn.Text = L("btn_play")
	stopBtn.Text = L("btn_stop")
	if C.liveBridge then
		C.liveBridge.checkBtn.Text = L("lb_btn_check")
		C.liveBridge.pullBtn.Text = L("lb_btn_pull_face")
		if C.liveBridge.pullBothBtn then
			C.liveBridge.pullBothBtn.Text = L("lb_btn_pull_both")
		end
		if C.refreshBodyInjectToggleUI then
			C.refreshBodyInjectToggleUI()
		end
	end
	resetRigBtn.Text = L("btn_reset_rig")
	savedPacksHdr.Text = L("sec_saved_packs")
	moonHintLbl.Text = L("moon_hint")
	moonRefreshBtn.Text = L("btn_moon_refresh")
	moonNextBtn.Text = L("btn_moon_next")
	moonNewBtn.Text = L("btn_moon_new")
	setChFaceTxt(L("ch_face"))
	setChEyeTxt(L("ch_eye"))
	setChMouthTxt(L("ch_mouth"))
	setChOrigTxt(L("ch_hide_orig"))
	moonInjectBtn.Text = L("btn_moon_inject")
	if C.moonSaveBakeBtn then C.moonSaveBakeBtn.Text = L("btn_moon_save_bake") end
	moonBakeBtn.Text = L("btn_moon_bake")
	advToggleBtn.Text = "  " .. (advOpen and L("btn_adv_open") or L("btn_adv_closed"))
	mergeHintLbl.Text = L("merge_hint")
	bindKfsBtn.Text = L("btn_bind_kfs")
	playBothBtn.Text = L("btn_play_both")
	stopBothBtn.Text = L("btn_stop")
	mergeKfsBtn.Text = L("btn_merge_kfs")
	saveModBtn.Text = L("btn_save_mod")
	makeScriptBtn.Text = L("btn_make_script")
	expHintLbl.Text = L("exp_hint")
	pngUI.bridgeCheckBtn.Text = L("btn_bridge_check")
	pngUI.bridgeGuideLbl.Text = L("bridge_guide")
	if pngUI.updateKeepSubBtn then pngUI.updateKeepSubBtn() end
	pngUI.scanBtn.Text = L("btn_scan")
	pngUI.exportBtn.Text = L("btn_export")
	updateBoundKfsLabel()
	updateLiveRigFeedback()
	updateLiveJsonFeedback()
	refreshEclipseSaves(getSelectedEclipseSave())
	apexUI.refreshSaves(apexUI.getSelectedSave())
	phaseUI.refreshSaves(phaseUI.getSelectedSave())
	C.stylUI.refreshSaves(C.stylUI.getSelectedSave())
	refreshMoonSaves(getSelectedMoonSave())
	if pngUI.expPreview.Text:sub(1, 2) == "--" then
		pngUI.expPreview.Text = L("exp_ph")
	end
end

refreshEclipseSaves()
apexUI.refreshSaves()
phaseUI.refreshSaves()
C.stylUI.refreshSaves()
refreshMoonSaves()

-- Live auto-watcher for Eclipse Animator Saves
local eclipseWatcherConns = {}
local function attachEclipseWatchers()
	for _, c in ipairs(eclipseWatcherConns) do c:Disconnect() end
	table.clear(eclipseWatcherConns)
	local container = getEclipseSavesContainer()
	if container then
		table.insert(eclipseWatcherConns, container.ChildAdded:Connect(function(ch)
			task.defer(function() refreshEclipseSaves(ch) end)
		end))
		table.insert(eclipseWatcherConns, container.ChildRemoved:Connect(function()
			task.defer(function() refreshEclipseSaves(getSelectedEclipseSave()) end)
		end))
	end
end
attachEclipseWatchers()
ServerStorage.ChildAdded:Connect(function(ch)
	if ch.Name == "Eclipse Animator Saves" then
		task.defer(function()
			attachEclipseWatchers()
			refreshEclipseSaves()
		end)
	end
end)

-- Live auto-watcher for Apex Animator Saves (__ApexAnimatorSaves under any Rig in Workspace)
workspace.DescendantAdded:Connect(function(desc)
	if desc.Name == "__ApexAnimatorSaves" and desc:IsA("Folder") then
		task.defer(function() apexUI.refreshSaves(apexUI.getSelectedSave()) end)
	elseif desc:IsA("Configuration") and desc.Parent and desc.Parent.Name == "__ApexAnimatorSaves" then
		task.defer(function() apexUI.refreshSaves(desc) end)
	end
end)
workspace.DescendantRemoving:Connect(function(desc)
	if (desc.Name == "__ApexAnimatorSaves" and desc:IsA("Folder"))
		or (desc:IsA("Configuration") and desc.Parent and desc.Parent.Name == "__ApexAnimatorSaves") then
		task.defer(function() apexUI.refreshSaves(apexUI.getSelectedSave()) end)
	end
end)

-- Live auto-watcher for Phase Animator Saves (ServerStorage.PhaseAnimatorSaves)
do
	local phaseConns = {}
	local function attachPhaseWatchers()
		for _, c in ipairs(phaseConns) do c:Disconnect() end
		table.clear(phaseConns)
		local container = ServerStorage:FindFirstChild("PhaseAnimatorSaves")
		if container and container:IsA("Folder") then
			table.insert(phaseConns, container.ChildAdded:Connect(function(ch)
				task.defer(function() phaseUI.refreshSaves(ch) end)
			end))
			table.insert(phaseConns, container.ChildRemoved:Connect(function()
				task.defer(function() phaseUI.refreshSaves(phaseUI.getSelectedSave()) end)
			end))
		end
	end
	attachPhaseWatchers()
	ServerStorage.ChildAdded:Connect(function(ch)
		if ch.Name == "PhaseAnimatorSaves" then
			task.defer(function()
				attachPhaseWatchers()
				phaseUI.refreshSaves()
			end)
		end
	end)
end

-- Live auto-watcher for Styl Animator Saves (ServerStorage.StylAnimator["Rig Animations"])
do
	local stylConns = {}
	local function attachStylWatchers()
		for _, c in ipairs(stylConns) do c:Disconnect() end
		table.clear(stylConns)
		local root = ServerStorage:FindFirstChild("StylAnimator")
		if root and root:IsA("Folder") then
			table.insert(stylConns, root.ChildAdded:Connect(function(ch)
				if ch.Name == "Rig Animations" then
					task.defer(function()
						attachStylWatchers()
						C.stylUI.refreshSaves()
					end)
				end
			end))
			local sub = root:FindFirstChild("Rig Animations")
			if sub and sub:IsA("Folder") then
				table.insert(stylConns, sub.ChildAdded:Connect(function(ch)
					task.defer(function() C.stylUI.refreshSaves(ch) end)
				end))
				table.insert(stylConns, sub.ChildRemoved:Connect(function()
					task.defer(function() C.stylUI.refreshSaves(C.stylUI.getSelectedSave()) end)
				end))
			end
		end
	end
	attachStylWatchers()
	ServerStorage.ChildAdded:Connect(function(ch)
		if ch.Name == "StylAnimator" then
			task.defer(function()
				attachStylWatchers()
				C.stylUI.refreshSaves()
			end)
		end
	end)
end

-- Live auto-watcher for Moon Animator 2 Saves (ServerStorage.MoonAnimator2Saves)
do
	local moonConns = {}
	local function attachMoonWatchers()
		for _, c in ipairs(moonConns) do c:Disconnect() end
		table.clear(moonConns)
		for _, folder in ipairs(getAllMoonSavesFolders()) do
			table.insert(moonConns, folder.ChildAdded:Connect(function(ch)
				task.defer(function() refreshMoonSaves(ch) end)
			end))
			table.insert(moonConns, folder.ChildRemoved:Connect(function()
				task.defer(function() refreshMoonSaves(getSelectedMoonSave()) end)
			end))
		end
	end
	attachMoonWatchers()
	ServerStorage.ChildAdded:Connect(function(ch)
		if ch.Name == "MoonAnimator2Saves" then
			task.defer(function()
				attachMoonWatchers()
				refreshMoonSaves()
			end)
		end
	end)
end

-- Live auto-watcher: watches ALL MoonAnimator2Saves folders in ServerStorage!
local moonWatcherConns = {}
local function attachAllMoonFolderWatchers()
	for _, c in ipairs(moonWatcherConns) do c:Disconnect() end
	table.clear(moonWatcherConns)
	for _, folder in ipairs(getAllMoonSavesFolders()) do
		table.insert(moonWatcherConns, folder.ChildAdded:Connect(function(ch)
			if ch:IsA("StringValue") then
				task.defer(function() refreshMoonSaves(ch) end)
			end
		end))
		table.insert(moonWatcherConns, folder.ChildRemoved:Connect(function()
			task.defer(function() refreshMoonSaves(getSelectedMoonSave()) end)
		end))
	end
end
attachAllMoonFolderWatchers()
ServerStorage.ChildAdded:Connect(function(ch)
	if ch.Name == "MoonAnimator2Saves" then
		attachAllMoonFolderWatchers()
		task.defer(function() refreshMoonSaves() end)
	end
end)
ServerStorage.ChildRemoved:Connect(function(ch)
	if ch.Name == "MoonAnimator2Saves" then
		attachAllMoonFolderWatchers()
		task.defer(function() refreshMoonSaves() end)
	end
end)

langBtn.MouseButton1Click:Connect(function()
	currentLang = (currentLang == "TR") and "EN" or "TR"
	plugin:SetSetting("RBXFaceLang", currentLang)
	refreshLanguageUI()
end)

-- ============================================================================
-- MOTOR6D + DECAL RIG HELPERS (MOON ANIMATOR 2 / ECLIPSE / RBXMONKEY)
-- ============================================================================
local LIMIT_X = 0.32
local LIMIT_Y = 0.28

local function clamp(v, lo, hi)
	if v < lo then return lo end
	if v > hi then return hi end
	return v
end

local lastRigHead = nil
local lastRigModel = nil

local function findHeadFromSelection()
	local sel = Selection:Get()
	for _, obj in ipairs(sel) do
		if obj:IsA("BasePart") and obj.Name == "Head" then
			lastRigHead, lastRigModel = obj, obj.Parent
			return obj, obj.Parent
		end
		local cur = obj
		while cur and cur ~= workspace and cur ~= game do
			if cur:IsA("Model") then
				local h = cur:FindFirstChild("Head")
				if h and h:IsA("BasePart") then
					lastRigHead, lastRigModel = h, cur
					return h, cur
				end
			end
			cur = cur.Parent
		end
		local desc = obj:FindFirstChild("Head", true)
		if desc and desc:IsA("BasePart") then
			lastRigHead, lastRigModel = desc, obj
			return desc, obj
		end
	end
	if lastRigHead and lastRigHead.Parent then
		return lastRigHead, lastRigModel or lastRigHead.Parent
	end
	for _, ch in ipairs(workspace:GetChildren()) do
		if ch:IsA("Model") and ch:FindFirstChild("Head") and ch:FindFirstChildOfClass("Humanoid") then
			local h = ch:FindFirstChild("Head")
			lastRigHead, lastRigModel = h, ch
			return h, ch
		end
	end
	return nil, nil
end

local loadedFileData = nil
local loadedFileRaw = nil
local loadedFileTag = nil

local function decodeModuleFaceData(mod)
	if not mod or not mod:IsA("ModuleScript") then return nil end
	local chunks = {}
	for _, ch in ipairs(mod:GetChildren()) do
		if ch:IsA("StringValue") and ch.Name:sub(1, 6) == "Chunk_" then
			table.insert(chunks, ch)
		end
	end
	if #chunks > 0 then
		table.sort(chunks, function(a, b) return a.Name < b.Name end)
		local parts = {}
		for _, ch in ipairs(chunks) do table.insert(parts, ch.Value) end
		local ok, data = pcall(function() return HttpService:JSONDecode(table.concat(parts)) end)
		if ok and type(data) == "table" then return data end
	end
	local m = mod.Source:match("%[=%[(.-)%]=%]")
	if m then
		local ok, data = pcall(function() return HttpService:JSONDecode(m) end)
		if ok and type(data) == "table" then return data end
	end
	return nil
end

local function writeFaceDataModule(parent, modName, encodedJson, headerComment)
	local mod = Instance.new("ModuleScript")
	mod.Name = modName
	if #encodedJson <= 170000 then
		mod.Source = headerComment .. "\n"
			.. "return game:GetService('HttpService'):JSONDecode([=[\n" .. encodedJson .. "\n]=])\n"
	else
		-- Unlimited animation length support: split into 160 KB StringValue chunks (bypasses 200 KB ModuleScript.Source limit!)
		local chunkSize = 160000
		local idx = 1
		local pos = 1
		while pos <= #encodedJson do
			local sv = Instance.new("StringValue")
			sv.Name = string.format("Chunk_%03d", idx)
			sv.Value = string.sub(encodedJson, pos, pos + chunkSize - 1)
			sv.Parent = mod
			pos += chunkSize
			idx += 1
		end
		mod.Source = headerComment .. " (Chunked: " .. tostring(idx - 1) .. " chunks)\n"
			.. "local HttpService = game:GetService('HttpService')\n"
			.. "local chunks = {}\n"
			.. "for _, ch in ipairs(script:GetChildren()) do\n"
			.. "	if ch:IsA('StringValue') and ch.Name:sub(1, 6) == 'Chunk_' then table.insert(chunks, ch) end\n"
			.. "end\n"
			.. "table.sort(chunks, function(a, b) return a.Name < b.Name end)\n"
			.. "local parts = {}\n"
			.. "for _, ch in ipairs(chunks) do table.insert(parts, ch.Value) end\n"
			.. "return HttpService:JSONDecode(table.concat(parts))\n"
	end
	mod.Parent = parent
	return mod
end

local function loadFaceData()
	local txt = jsonInput.Text
	if loadedFileData and txt == loadedFileTag then
		return loadedFileData
	end
	if txt and txt:match("%S") then
		if txt ~= loadedFileTag then
			loadedFileData = nil
			loadedFileRaw = nil
			loadedFileTag = nil
		end
		local ok, data = pcall(function() return HttpService:JSONDecode(txt) end)
		if ok and type(data) == "table" then
			return data
		end
	end
	for _, obj in ipairs(Selection:Get()) do
		if obj:IsA("ModuleScript") then
			local data = decodeModuleFaceData(obj)
			if data then return data end
		end
	end
	local folder = ReplicatedStorage:FindFirstChild("RBXFaceAnims")
	if folder then
		local children = folder:GetChildren()
		for i = #children, 1, -1 do
			local data = decodeModuleFaceData(children[i])
			if data then return data end
		end
	end
	return nil
end
C.loadFaceData = loadFaceData

local FACE_ONLY_PARTS = {
	RBXFullFacePart = true,
	RBXEyePart = true,
	RBXPupilPart = true,
	RBXLeftPupilPart = true,
	RBXRightPupilPart = true,
	RBXLeftEyePart = true,
	RBXRightEyePart = true,
	RBXMouthPart = true,
}

local function kfsHasBodyPoses(kfs)
	if not kfs or not kfs:IsA("KeyframeSequence") then return false end
	for _, kf in ipairs(kfs:GetKeyframes()) do
		for _, desc in ipairs(kf:GetDescendants()) do
			if desc:IsA("Pose") and desc.Weight > 0 and not FACE_ONLY_PARTS[desc.Name] then
				return true
			end
		end
	end
	return false
end

local function resolveTargetBodyKfs(rigModel)
	if boundBodyKfs and boundBodyKfs.Parent then
		return boundBodyKfs
	end
	for _, obj in ipairs(Selection:Get()) do
		if obj:IsA("KeyframeSequence") and kfsHasBodyPoses(obj) then
			boundBodyKfs = obj
			updateBoundKfsLabel()
			return obj
		end
	end
	if rigModel then
		local saves = rigModel:FindFirstChild("AnimSaves")
		if saves then
			local list = saves:GetChildren()
			-- Prefer raw rbxmonkey body KFS (not _WithFace and not RBXFaceAnim_*), then any KFS with body poses
			local fallbackWithFace = nil
			for i = #list, 1, -1 do
				local item = list[i]
				if item:IsA("KeyframeSequence") and kfsHasBodyPoses(item) then
					if not item.Name:match("_WithFace$") and not item.Name:match("^RBXFaceAnim_") then
						return item
					elseif not fallbackWithFace then
						fallbackWithFace = item
					end
				end
			end
			if fallbackWithFace then return fallbackWithFace end
		end
	end
	return nil
end

local function ensurePlayerModule()
	local mod = ReplicatedStorage:FindFirstChild("RBXFacePlayer")
	if not mod then
		mod = Instance.new("ModuleScript")
		mod.Name = "RBXFacePlayer"
		mod.Parent = ReplicatedStorage
	end
	mod.Source = PLAYER_MODULE_SOURCE
	return mod
end

local function getPluginHeadRadius(head, zExtra)
	local mesh = head:FindFirstChildOfClass("SpecialMesh")
	local zScale = (mesh and mesh.Scale.Z) or 1.0
	-- R6 SpecialMesh (MeshType.Head) front apex is at 0.50 * Size.Z * Scale.Z
	return head.Size.Z * 0.50 * zScale + (zExtra or 0.006)
end

local function findPluginLayerPart(head, partName)
	local rigModel = head.Parent
	return (rigModel and rigModel:FindFirstChild(partName)) or head:FindFirstChild(partName)
end

local function ensurePluginMotorDecalLayer(head, partName, motorName, zExtra)
	local rigModel = head.Parent or head
	local mesh = head:FindFirstChildOfClass("SpecialMesh")
	local xScale = (mesh and mesh.Scale.X) or 1.0
	local yScale = (mesh and mesh.Scale.Y) or 1.0
	local radius = getPluginHeadRadius(head, zExtra)
	local baseW = (mesh and (head.Size.Z * xScale) or head.Size.X) * 0.81
	local baseH = head.Size.Y * yScale * 0.81

	-- Place Part directly under rigModel (standard R6/R15 hierarchy required by Eclipse, Moon Animator 2 & rbxmonkey!)
	local fp = rigModel:FindFirstChild(partName)
	local oldUnderHead = head:FindFirstChild(partName)
	if oldUnderHead and oldUnderHead ~= fp then
		if fp then
			oldUnderHead:Destroy()
		else
			oldUnderHead.Parent = rigModel
			fp = oldUnderHead
		end
	end

	if not fp then
		fp = Instance.new("Part")
		fp.Name = partName
		fp.Transparency = 1
		fp.CanCollide = false
		fp.CanQuery = false
		fp.CanTouch = false
		fp.Massless = true
		fp.CastShadow = false
		fp.Anchored = false
		fp.Size = Vector3.new(baseW, baseH, 0.001)
		fp.CFrame = head.CFrame * CFrame.new(0, 0, -radius)
		fp.Parent = rigModel
	else
		fp.Size = Vector3.new(baseW, baseH, 0.001)
		local oldMesh = fp:FindFirstChildOfClass("SpecialMesh")
		if oldMesh then oldMesh:Destroy() end
		local oldWeld = fp:FindFirstChild("OrbitWeld")
		if oldWeld then oldWeld:Destroy() end
		local oldGui = fp:FindFirstChild("FaceGui")
		if oldGui then oldGui:Destroy() end
	end

	local motor = head:FindFirstChild(motorName)
	if not motor or not motor:IsA("Motor6D") then
		if motor then motor:Destroy() end
		motor = Instance.new("Motor6D")
		motor.Name = motorName
		motor.Parent = head
	end
	motor.Part0 = head
	motor.Part1 = fp
	motor.C0 = CFrame.new(0, 0, 0)
	motor.C1 = CFrame.new(0, 0, radius)
	motor.Transform = CFrame.new()

	local decalName = (partName == "RBXExtraPart" and "RBXExtraFaceDecal1")
		or (string.match(partName, "^RBXExtraPart_(%d+)$") and ("RBXExtraFaceDecal" .. string.match(partName, "^RBXExtraPart_(%d+)$")))
		or (partName == "RBXFullFacePart" and "RBXFullFaceDecal")
		or (string.sub(partName, -4) == "Part" and (string.sub(partName, 1, -5) .. "FaceDecal"))
		or (partName .. "FaceDecal")
	local decal = fp:FindFirstChildOfClass("Decal")
	local decalZ = (partName:find("Pupil") and 6) or (partName == "RBXMouthPart" and 4) or (partName:find("Eye") and 3) or 2
	if not decal or not decal:IsA("Decal") then
		decal = Instance.new("Decal")
		decal.Name = decalName
		decal.Face = Enum.NormalId.Front
		decal.Transparency = 0
		decal.ZIndex = decalZ
		decal.Texture = ""
		decal.Parent = fp
	else
		if decal.Name == "FaceDecal" then decal.Name = decalName end
		decal.ZIndex = decalZ
		decal.Transparency = 0
	end
	return fp, motor, decal
end

local function computeOrbitCFrame(head, x, y, limitEnabled, rot)
	local mesh = head:FindFirstChildOfClass("SpecialMesh")
	local yScale = (mesh and mesh.Scale.Y) or 1.0
	local headH = head.Size.Y * yScale
	local nx = x or 0
	local ny = y or 0
	if limitEnabled then
		nx = clamp(nx, -LIMIT_X, LIMIT_X)
		ny = clamp(ny, -LIMIT_Y, LIMIT_Y)
	end
	local yaw = nx * 1.48
	local yPos = ny * headH * 0.96
	return CFrame.Angles(0, yaw, 0) * CFrame.new(0, yPos, 0) * CFrame.Angles(0, 0, rot or 0)
end

local function updatePluginMotorDecalLayer(head, partName, motorName, texUrl, x, y, sx, sy, limitEnabled, rot)
	local fp = findPluginLayerPart(head, partName)
	if not fp then return end
	local decal = fp:FindFirstChildOfClass("Decal")
	local motor = head:FindFirstChild(motorName)
	-- Hide legacy Decal so all Motor6D face layers use SurfaceGui with strict ZOffset (never z-fights from any camera angle!)
	if decal then
		if decal.Texture ~= "" then decal.Texture = "" end
		if decal.Transparency ~= 1 then decal.Transparency = 1 end
	end
	local oldPupilGui = fp:FindFirstChild("PupilGui")
	if oldPupilGui then oldPupilGui:Destroy() end

	local sg = fp:FindFirstChild("FaceLayerGui")
	local img = sg and sg:FindFirstChild("LayerImg")
	if not texUrl or texUrl == "" then
		if sg and sg:IsA("SurfaceGui") then sg.Enabled = false end
		if img and img:IsA("ImageLabel") and img.Image ~= "" then img.Image = "" end
		return
	end

	local exIdx = tonumber(partName:match("^RBXExtraPart_(%d+)$"))
	local zOff = (exIdx and (7 + exIdx))
		or (partName:find("Extra") and 8)
		or (partName == "RBXMouthPart" and 7)
		or (partName:find("Pupil") and 5)
		or (partName:find("Eye") and 2)
		or 1
	if not sg or not sg:IsA("SurfaceGui") then
		sg = Instance.new("SurfaceGui")
		sg.Name = "FaceLayerGui"
		sg.Face = Enum.NormalId.Front
		sg.LightInfluence = 1
		sg.SizingMode = Enum.SurfaceGuiSizingMode.PixelsPerStud
		sg.PixelsPerStud = 200
		sg.ZOffset = zOff
		sg.AlwaysOnTop = false
		sg.ClipsDescendants = false
		sg.Parent = fp
	else
		if sg.ZOffset ~= zOff then sg.ZOffset = zOff end
	end
	if not img or not img:IsA("ImageLabel") then
		img = Instance.new("ImageLabel")
		img.Name = "LayerImg"
		img.Size = UDim2.fromScale(1, 1)
		img.BackgroundTransparency = 1
		img.ScaleType = Enum.ScaleType.Stretch
		img.Parent = sg
	end
	sg.Enabled = true
	if img.Image ~= texUrl then img.Image = texUrl end
	if img.ImageTransparency ~= 0 then img.ImageTransparency = 0 end

	local mesh = head:FindFirstChildOfClass("SpecialMesh")
	local xScale = (mesh and mesh.Scale.X) or 1.0
	local yScale = (mesh and mesh.Scale.Y) or 1.0
	local baseW = (mesh and (head.Size.Z * xScale) or head.Size.X) * 0.81
	local baseH = head.Size.Y * yScale * 0.81

	local tf = computeOrbitCFrame(head, x, y, limitEnabled, rot)
	if motor and motor:IsA("Motor6D") then
		-- C0 updates Part1 immediately in Studio Edit Mode (unlike Transform which only runs in Play Mode)!
		local zExtra = (exIdx and (0.036 + (exIdx - 1) * 0.002))
			or (partName == "RBXExtraPart" and 0.036)
			or (partName == "RBXPupilPart" and 0.032)
			or (partName == "RBXLeftPupilPart" and 0.0324)
			or (partName == "RBXRightPupilPart" and 0.0328)
			or (partName == "RBXMouthPart" and 0.022)
			or (partName == "RBXRightEyePart" and 0.020)
			or (partName == "RBXLeftEyePart" and 0.019)
			or (partName == "RBXEyePart" and 0.018)
			or 0.015
		motor.Transform = CFrame.new()
		motor.C0 = tf
		motor.C1 = CFrame.new(0, 0, getPluginHeadRadius(head, zExtra))
	end
	fp.Size = Vector3.new(math.max(0.05, baseW * (sx or 1)), math.max(0.05, baseH * (sy or 1)), 0.001)
end

local function ensurePluginCleanDecalLayer(head, decalName, zIndex)
	local dec = head:FindFirstChild(decalName)
	if not dec or not dec:IsA("Decal") then
		if dec then dec:Destroy() end
		dec = Instance.new("Decal")
		dec.Name = decalName
		dec.Face = Enum.NormalId.Front
		dec.Texture = ""
		dec.Transparency = 0
		dec.ZIndex = zIndex or 2
		dec.Parent = head
	else
		dec.Face = Enum.NormalId.Front
		dec.ZIndex = zIndex or dec.ZIndex
		dec.Transparency = 0
	end
	return dec
end

local function isPluginCleanDecalMode(head)
	local attr = head:GetAttribute("FaceAnim_SetupMode")
	if attr == "CLEAN_DECAL" then return true end
	if attr == "MOTOR6D" then return false end
	if head:FindFirstChild("RBXEyeDecal") or head:FindFirstChild("RBXMouthDecal") or head:FindFirstChild("RBXFullFaceDecal") then
		return true
	end
	return false
end

local function findOriginalFaceDecal(head)
	local f = head:FindFirstChild("face")
	if f and f:IsA("Decal") then return f end
	for _, ch in ipairs(head:GetChildren()) do
		if ch:IsA("Decal") and ch.Name ~= "RBXFullFaceDecal" and ch.Name ~= "RBXEyeDecal" and ch.Name ~= "RBXLeftEyeDecal" and ch.Name ~= "RBXRightEyeDecal" and ch.Name ~= "RBXMouthDecal" then
			return ch
		end
	end
	return nil
end

local function setupSelectedRig(overrideMode)
	local head, model = findHeadFromSelection()
	if not head then
		setStatus(L("err_no_head"), C.red)
		return nil, nil
	end

	local origDecal = findOriginalFaceDecal(head)
	if origDecal and not head:GetAttribute("FaceAnim_OrigTexture") then
		head:SetAttribute("FaceAnim_OrigTexture", origDecal.Texture)
	end

	for _, oldName in ipairs({"RBXFacePart", "RBXFaceGui"}) do
		local old = head:FindFirstChild(oldName)
		if old then old:Destroy() end
	end

	local mode = overrideMode or selectedSetupMode
	head:SetAttribute("FaceAnim_SetupMode", mode)

	if mode == "CLEAN_DECAL" then
		-- Clean up any leftover Motor6D parts when switching to Clean Decal mode
		local rigModel = head.Parent or head
		for _, pair in ipairs({
			{"RBXFullFacePart", "FullFaceMotor"},
			{"RBXEyePart", "EyeMotor"},
			{"RBXLeftEyePart", "LeftEyeMotor"},
			{"RBXRightEyePart", "RightEyeMotor"},
		{"RBXPupilPart", "PupilMotor"},
		{"RBXLeftPupilPart", "LeftPupilMotor"},
		{"RBXRightPupilPart", "RightPupilMotor"},
			{"RBXMouthPart", "MouthMotor"},
			{"RBXExtraPart", "ExtraMotor"},
			{"RBXExtraPart_2", "ExtraMotor_2"},
			{"RBXExtraPart_3", "ExtraMotor_3"},
			{"RBXExtraPart_4", "ExtraMotor_4"},
			{"RBXExtraPart_5", "ExtraMotor_5"},
			{"RBXExtraPart_6", "ExtraMotor_6"},
			{"RBXExtraPart_7", "ExtraMotor_7"},
			{"RBXExtraPart_8", "ExtraMotor_8"},
		}) do
			local m = head:FindFirstChild(pair[2])
			if m then m:Destroy() end
			local fp = rigModel:FindFirstChild(pair[1]) or head:FindFirstChild(pair[1])
			if fp then fp:Destroy() end
		end
		ensurePluginCleanDecalLayer(head, "RBXFullFaceDecal", 2)
		ensurePluginCleanDecalLayer(head, "RBXEyeDecal", 3)
		ensurePluginCleanDecalLayer(head, "RBXMouthDecal", 4)
		ensurePlayerModule()
		setStatus(string.format(L("ok_setup_clean"), (model and model.Name or head.Name)), C.green)
	else
		-- Clean up Clean Decal layers when switching to Animated Motor6D mode
		for _, dName in ipairs({"RBXFullFaceDecal", "RBXEyeDecal", "RBXMouthDecal"}) do
			local d = head:FindFirstChild(dName)
			if d then d:Destroy() end
		end
		ensurePluginMotorDecalLayer(head, "RBXFullFacePart", "FullFaceMotor", 0.015)
		ensurePluginMotorDecalLayer(head, "RBXEyePart", "EyeMotor", 0.018)
		ensurePluginMotorDecalLayer(head, "RBXLeftEyePart", "LeftEyeMotor", 0.019)
		ensurePluginMotorDecalLayer(head, "RBXRightEyePart", "RightEyeMotor", 0.020)
		ensurePluginMotorDecalLayer(head, "RBXPupilPart", "PupilMotor", 0.032)
		ensurePluginMotorDecalLayer(head, "RBXLeftPupilPart", "LeftPupilMotor", 0.0324)
		ensurePluginMotorDecalLayer(head, "RBXRightPupilPart", "RightPupilMotor", 0.0328)
		ensurePluginMotorDecalLayer(head, "RBXMouthPart", "MouthMotor", 0.022)
		ensurePluginMotorDecalLayer(head, "RBXExtraPart", "ExtraMotor", 0.036)
		if ensurePluginExtraLayersFromData then
			local okJ, jData = pcall(loadFaceData)
			if okJ and type(jData) == "table" then
				ensurePluginExtraLayersFromData(head, jData)
			end
		end
		ensurePlayerModule()
		setStatus(string.format(L("ok_setup_motor"), (model and model.Name or head.Name)), C.green)
	end

	return head, model
end

ensurePluginExtraLayersFromData = function(head, data)
	if not head or not head.Parent or type(data) ~= "table" then return 0, 0 end
	if isPluginCleanDecalMode(head) then return 0, 0 end
	local maxIdx = tonumber(data.extra_layer_count) or 0
	if type(data.extra_layers) == "table" then
		for _, exLyr in ipairs(data.extra_layers) do
			local idx = tonumber(exLyr.index) or 1
			if idx > maxIdx then maxIdx = idx end
		end
	end
	if maxIdx <= 0 and (data.extra_enabled == true) then
		maxIdx = 1
	end
	maxIdx = math.min(maxIdx, 8)
	local created = 0
	for i = 1, maxIdx do
		local pName = (i == 1) and "RBXExtraPart" or ("RBXExtraPart_" .. i)
		local mName = (i == 1) and "ExtraMotor" or ("ExtraMotor_" .. i)
		local existed = (findPluginLayerPart(head, pName) ~= nil) and (head:FindFirstChild(mName) ~= nil)
		ensurePluginMotorDecalLayer(head, pName, mName, 0.036 + (i - 1) * 0.002)
		if not existed then
			created += 1
		end
	end
	return created, maxIdx
end

tryAutoSyncExtraLayersFromJson = function(decoded)
	if type(decoded) ~= "table" then return end
	local head = findHeadFromSelection()
	if not head or not head:GetAttribute("FaceAnim_SetupMode") then return end
	if isPluginCleanDecalMode(head) then return end
	local created, totalFx = ensurePluginExtraLayersFromData(head, decoded)
	if created > 0 then
		if lang == "TR" then
			setStatus(string.format("✨ JSON'da %d Extra FX katmanı algılandı — %d yeni RBXExtraPart otomatik oluşturuldu!", totalFx, created), C.green)
		else
			setStatus(string.format("✨ Detected %d Extra FX layer(s) in JSON — auto-created %d missing RBXExtraPart(s)!", totalFx, created), C.green)
		end
	end
end

local previewConn = nil
local previewHead = nil
local savedBodyMotors = {} -- [Motor6D] = original C0
local pluginPreloadedUrls = {}
local previewState = nil -- { mode, head, rigModel, faceData, poseTracks, motorByPart1, markerTracks, kfsHasFaceMarkers, origDecal, origTex, duration, fps, frameStart, curTime, paused }

local function updateScrubberUI(t, duration, fps, frameStart, paused)
	local dur = math.max(duration or 0, 0.001)
	local ratio = math.clamp((t or 0) / dur, 0, 1)
	scrubFill.Size = UDim2.new(ratio, 0, 1, 0)
	scrubKnob.Position = UDim2.new(ratio, 0, 0.5, 0)
	local fRate = (fps and fps > 0) and fps or 30
	local fStart = frameStart or 1
	local curFrame = math.floor((t or 0) * fRate + 0.5) + fStart
	local maxFrame = math.floor(dur * fRate + 0.5) + fStart
	scrubTimeLbl.Text = string.format("%.2fs / %.2fs  ·  F %d / %d%s", t or 0, dur, curFrame, maxFrame, paused and "  [PAUSED]" or "")
	scrubPauseBtn.Text = paused and "▶" or "⏸"
end

local function ensureFaceAssetsFolder(parentFolder, folderName, data)
	if not parentFolder or type(data) ~= "table" then return nil, {} end
	local folder = parentFolder:FindFirstChild(folderName)
	if not folder or not folder:IsA("Folder") then
		folder = Instance.new("Folder")
		folder.Name = folderName
		folder.Parent = parentFolder
	end

	local existingByUrl = {}
	for _, ch in ipairs(folder:GetChildren()) do
		if ch:IsA("Decal") and ch.Texture ~= "" then
			existingByUrl[ch.Texture] = ch
		end
	end

	local decalsList = {}
	local seen = {}
	local function collect(track)
		if type(track) ~= "table" then return end
		for _, kf in ipairs(track) do
			local url = kf and kf.roblox_texture_url
			if type(url) == "string" and url ~= "" and not seen[url] then
				seen[url] = true
				local dec = existingByUrl[url]
				if not dec then
					local aid = tostring((kf and kf.roblox_asset_id) or url:match("(%d+)") or "asset")
					local rawName = tostring((kf and kf.name) or "Face"):gsub("[^%w_%-]", "_")
					if rawName == "" then rawName = "Face" end
					dec = Instance.new("Decal")
					dec.Name = (rawName == aid) and ("Face_" .. aid) or (rawName .. "_" .. aid)
					dec.Face = Enum.NormalId.Front
					dec.Texture = url
					dec.Parent = folder
					existingByUrl[url] = dec
				end
				table.insert(decalsList, dec)
			end
		end
	end

	collect(data.face_keyframes)
	collect(data.eye_keyframes)
	collect(data.left_eye_keyframes)
	collect(data.right_eye_keyframes)
	collect(data.pupil_keyframes)
	collect(data.left_pupil_keyframes)
	collect(data.right_pupil_keyframes)
	collect(data.mouth_keyframes)
	collect(data.extra_keyframes)
	if type(data.extra_layers) == "table" then
		for _, exLyr in ipairs(data.extra_layers) do
			if type(exLyr) == "table" then
				collect(exLyr.keyframes)
			end
		end
	end
	return folder, decalsList
end

local isPreloadingFaces = false
local activePreloadToken = 0
local pendingPreviewLaunch = nil

local function cancelActivePreload()
	activePreloadToken += 1
	isPreloadingFaces = false
	pendingPreviewLaunch = nil
	preloadBarWrap.Visible = false
	if C.activeWarmPart then
		pcall(function() C.activeWarmPart:Destroy() end)
		C.activeWarmPart = nil
	end
end

local function preloadFaceDataAsync(data, onReady)
	if type(data) ~= "table" then
		onReady({})
		return
	end
	local _, allDecals = ensureFaceAssetsFolder(ReplicatedStorage, "RBXFaceCache", data)
	local toLoad = {}
	local toLoadUrls = {}
	for _, dec in ipairs(allDecals) do
		if dec.Texture ~= "" and not pluginPreloadedUrls[dec.Texture] and not toLoadUrls[dec.Texture] then
			table.insert(toLoad, dec)
			toLoadUrls[dec.Texture] = true
		end
	end

	activePreloadToken += 1
	local myToken = activePreloadToken
	isPreloadingFaces = true
	pendingPreviewLaunch = onReady

	local totalAll = #allDecals
	local total = #toLoad

	-- Always show clear visual preload bar feedback on 1st click (2nd click skips immediately!)
	preloadBarWrap.Visible = true
	preloadFill.BackgroundColor3 = C.amber

	if total == 0 then
		preloadFill.Size = UDim2.new(1, 0, 1, 0)
		preloadFill.BackgroundColor3 = C.green
		preloadLbl.Text = string.format("✓ %d / %d  %s", totalAll, totalAll, (currentLang == "TR") and "yüz hazır (önbellekten) · Oynatılıyor..." or "faces ready (cached) · Playing...")
		setStatus(preloadLbl.Text, C.green)
		task.delay(0.35, function()
			if myToken ~= activePreloadToken then return end
			isPreloadingFaces = false
			pendingPreviewLaunch = nil
			preloadBarWrap.Visible = false
			onReady({})
		end)
		return
	end

	local done = 0
	local succeededIds = {}
	local failedSet = {}
	local failedIds = {}

	preloadFill.Size = UDim2.new(0.04, 0, 1, 0)
	preloadLbl.Text = string.format(L("preload_progress"), 0, total) .. "  ·  " .. L("preload_hint")
	setStatus(string.format(L("preload_progress"), 0, total), C.amber)

	task.spawn(function()
		local t0 = os.clock()
		-- Warm textures in Studio's live GPU renderer via 1x1 hidden ImageLabels in the widget!
		local warmBox = root:FindFirstChild("RBXFacePreloadWarmer")
		local warmLabels = {}
		local preloadTargets = {}
		for _, dec in ipairs(toLoad) do
			table.insert(preloadTargets, dec)
			if warmBox then
				local img = Instance.new("ImageLabel")
				img.Size = UDim2.fromOffset(1, 1)
				img.BackgroundTransparency = 1
				img.ImageTransparency = 0.99
				img.Image = dec.Texture
				img.Parent = warmBox
				table.insert(warmLabels, img)
				table.insert(preloadTargets, img)
			end
		end

		local totalCallbacks = math.max(#preloadTargets, 1)
		pcall(function()
			ContentProvider:PreloadAsync(preloadTargets, function(assetId, status)
				if myToken ~= activePreloadToken then return end
				done += 1
				local shortId = tostring(assetId):match("(%d+)$") or tostring(assetId)
				if status == Enum.AssetFetchStatus.Success then
					pluginPreloadedUrls[assetId] = true
					succeededIds[shortId] = true
				elseif status == Enum.AssetFetchStatus.Failure or status == Enum.AssetFetchStatus.TimedOut then
					failedSet[shortId] = true
				end
				local approxFaces = math.min(total, math.ceil((done / totalCallbacks) * total))
				local pct = math.clamp(done / totalCallbacks, 0, 0.92)
				preloadFill.Size = UDim2.new(pct, 0, 1, 0)
				preloadLbl.Text = string.format(L("preload_progress"), approxFaces, total) .. "  ·  " .. L("preload_hint")
			end)
		end)

		-- Wait briefly (max 1.2s) for 2D ImageLabels + force 3D Decal GPU upload via temporary frustum Part!
		if #warmLabels > 0 and myToken == activePreloadToken then
			local gpuStart = os.clock()
			while (os.clock() - gpuStart) < 1.0 do
				if myToken ~= activePreloadToken then break end
				local loadedCnt = 0
				for _, img in ipairs(warmLabels) do
					if img.IsLoaded then loadedCnt += 1 end
				end
				local pct = 0.85 + 0.08 * (loadedCnt / #warmLabels)
				preloadFill.Size = UDim2.new(pct, 0, 1, 0)
				if loadedCnt >= #warmLabels then break end
				task.wait(0.05)
			end
			for _, img in ipairs(warmLabels) do
				pcall(function() img:Destroy() end)
			end
		end

		-- Force 3D Decal GPU upload inside the active Studio camera frustum (invisible 0.98 transparency decals)
		if #toLoad > 0 and myToken == activePreloadToken then
			local cam = workspace.CurrentCamera
			if cam then
				if C.activeWarmPart then
					pcall(function() C.activeWarmPart:Destroy() end)
					C.activeWarmPart = nil
				end
				local warmPart = Instance.new("Part")
				warmPart.Name = "__KanirFaceGPUWarm"
				warmPart.Archivable = false
				warmPart.Anchored = true
				warmPart.CanCollide = false
				warmPart.CanQuery = false
				warmPart.CanTouch = false
				warmPart.CastShadow = false
				warmPart.Transparency = 1
				warmPart.Size = Vector3.new(0.12, 0.12, 0.05)
				warmPart.CFrame = cam.CFrame * CFrame.new(0, 0, -2.5)
				for idx, dec in ipairs(toLoad) do
					local wd = Instance.new("Decal")
					wd.Name = "W_" .. tostring(idx)
					wd.Face = Enum.NormalId.Back
					wd.Transparency = 0.98
					wd.Texture = dec.Texture
					wd.Parent = warmPart
				end
				warmPart.Parent = cam
				C.activeWarmPart = warmPart
				for frameStep = 1, 5 do
					if myToken ~= activePreloadToken then break end
					if cam and warmPart.Parent then
						warmPart.CFrame = cam.CFrame * CFrame.new(0, 0, -2.5)
					end
					preloadFill.Size = UDim2.new(0.93 + 0.07 * (frameStep / 5), 0, 1, 0)
					RunService.RenderStepped:Wait()
				end
				pcall(function() warmPart:Destroy() end)
				if C.activeWarmPart == warmPart then C.activeWarmPart = nil end
			end
		end

		if myToken ~= activePreloadToken then return end
		for _, dec in ipairs(toLoad) do
			local sid = tostring(dec.Texture):match("(%d+)$") or tostring(dec.Texture)
			if succeededIds[sid] then
				pluginPreloadedUrls[dec.Texture] = true
			end
		end
		for shortId in pairs(failedSet) do
			if not succeededIds[shortId] then
				table.insert(failedIds, shortId)
			end
		end
		table.sort(failedIds)
		print(string.format("[KanirFace -> Preload] Warmed %d/%d face textures (failed=%d) in %.2fs", total - #failedIds, total, #failedIds, os.clock() - t0))
		preloadFill.Size = UDim2.new(1, 0, 1, 0)
		if #failedIds > 0 then
			preloadFill.BackgroundColor3 = C.red
			preloadLbl.Text = string.format(L("preload_partial_warn"), #failedIds, table.concat(failedIds, ", "))
			playWarnSound()
		else
			preloadFill.BackgroundColor3 = C.green
			preloadLbl.Text = string.format("✓ %d / %d  %s", total, total, (currentLang == "TR") and "yüz yüklendi · Oynatılıyor!" or "faces loaded · Playing!")
		end
		-- Ensure bar is visible long enough to give clear visual confirmation (skippable via 2nd click)
		local elapsed = os.clock() - t0
		if elapsed < 0.45 then
			task.wait(0.45 - elapsed)
		end
		if myToken ~= activePreloadToken then return end
		isPreloadingFaces = false
		pendingPreviewLaunch = nil
		preloadBarWrap.Visible = false
		onReady(failedIds)
	end)
end

local function preloadFaceDataInStudio(data)
	if type(data) ~= "table" then return 0 end
	local _, allDecals = ensureFaceAssetsFolder(ReplicatedStorage, "RBXFaceCache", data)
	local toLoad = {}
	for _, dec in ipairs(allDecals) do
		if not pluginPreloadedUrls[dec.Texture] then
			table.insert(toLoad, dec)
		end
	end
	if #toLoad > 0 then
		setStatus(string.format(L("preloading"), #toLoad), C.amber)
		pcall(function()
			ContentProvider:PreloadAsync(toLoad)
		end)
		for _, dec in ipairs(toLoad) do
			pluginPreloadedUrls[dec.Texture] = true
		end
	end
	return #toLoad
end

local function stopPreview(keepSavedPackJson)
	cancelActivePreload()
	if previewConn then
		previewConn:Disconnect()
		previewConn = nil
	end
	previewState = nil
	updateScrubberUI(0, 0, 30, 1, false)
	-- Restore all body Motor6Ds modified during combined preview
	for motor, origC0 in pairs(savedBodyMotors) do
		if motor and motor.Parent then
			motor.C0 = origC0
			motor.Transform = CFrame.new()
		end
	end
	table.clear(savedBodyMotors)

	if previewHead and previewHead.Parent then
		for _, dName in ipairs({"RBXFullFaceDecal", "RBXEyeDecal", "RBXLeftEyeDecal", "RBXRightEyeDecal", "RBXMouthDecal"}) do
			local dec = previewHead:FindFirstChild(dName)
			if dec and dec:IsA("Decal") then
				dec.Texture = ""
				dec.Transparency = 0
			end
		end
		local pMesh = previewHead:FindFirstChildOfClass("SpecialMesh")
		local pBaseW = (pMesh and (previewHead.Size.Z * pMesh.Scale.X) or previewHead.Size.X) * 0.81
		local pBaseH = previewHead.Size.Y * ((pMesh and pMesh.Scale.Y) or 1.0) * 0.81
		for _, pair in ipairs({
			{"RBXFullFacePart", "FullFaceMotor"},
			{"RBXEyePart", "EyeMotor"},
			{"RBXLeftEyePart", "LeftEyeMotor"},
			{"RBXRightEyePart", "RightEyeMotor"},
			{"RBXPupilPart", "PupilMotor"},
			{"RBXLeftPupilPart", "LeftPupilMotor"},
			{"RBXRightPupilPart", "RightPupilMotor"},
			{"RBXMouthPart", "MouthMotor"},
			{"RBXExtraPart", "ExtraMotor"},
			{"RBXExtraPart_2", "ExtraMotor_2"},
			{"RBXExtraPart_3", "ExtraMotor_3"},
			{"RBXExtraPart_4", "ExtraMotor_4"},
			{"RBXExtraPart_5", "ExtraMotor_5"},
			{"RBXExtraPart_6", "ExtraMotor_6"},
			{"RBXExtraPart_7", "ExtraMotor_7"},
			{"RBXExtraPart_8", "ExtraMotor_8"},
		}) do
			local m = previewHead:FindFirstChild(pair[2])
			if m and m:IsA("Motor6D") then
				m.C0 = CFrame.new()
				m.Transform = CFrame.new()
			end
			local fp = findPluginLayerPart(previewHead, pair[1])
			if fp and fp:IsA("BasePart") then
				fp.Size = Vector3.new(pBaseW, pBaseH, 0.001)
			end
			local dec = fp and fp:FindFirstChildOfClass("Decal")
			if dec then
				-- Clear texture only if we are restoring original face; keep Transparency = 0 so future edits are immediately visible
				dec.Texture = ""
				dec.Transparency = 0
			end
			for _, gName in ipairs({"FaceLayerGui", "PupilGui"}) do
				local g = fp and fp:FindFirstChild(gName)
				if g and g:IsA("SurfaceGui") then
					g.Enabled = false
					local img = g:FindFirstChildOfClass("ImageLabel")
					if img then img.Image = "" end
				end
			end
		end
		local origDecal = findOriginalFaceDecal(previewHead)
		local origTex = previewHead:GetAttribute("FaceAnim_OrigTexture")
		if origDecal then
			if origTex and origTex ~= "" then origDecal.Texture = origTex end
			origDecal.Transparency = 0
		end
	end
	if not keepSavedPackJson and C.activeSavedPackName ~= nil then
		local restored = C.savedPackJsonBackup or ""
		C.activeSavedPackName = nil
		C.savedPackJsonBackup = nil
		jsonInput.Text = restored
		updateLiveJsonFeedback()
	end
	setStatus(L("stopped"), C.blue)
end

local function sampleStep(track, t)
	if not track or #track == 0 then return nil end
	local chosen = nil
	for _, kf in ipairs(track) do
		if kf.time_sec <= t + 0.0001 then chosen = kf else break end
	end
	return chosen
end

local function sampleTransform(track, t)
	if not track or #track == 0 then return 0, 0, 1, 1, 0 end
	if t <= track[1].time_sec then
		local k = track[1]
		return k.x or 0, k.y or 0, k.sx or 1, k.sy or 1, k.rot or 0
	end
	local last = track[#track]
	if t >= last.time_sec then
		return last.x or 0, last.y or 0, last.sx or 1, last.sy or 1, last.rot or 0
	end
	for i = 1, #track - 1 do
		local a, b = track[i], track[i + 1]
		if t >= a.time_sec and t <= b.time_sec then
			local alpha = (t - a.time_sec) / math.max(b.time_sec - a.time_sec, 1e-5)
			return (a.x or 0) + ((b.x or 0) - (a.x or 0)) * alpha,
				(a.y or 0) + ((b.y or 0) - (a.y or 0)) * alpha,
				(a.sx or 1) + ((b.sx or 1) - (a.sx or 1)) * alpha,
				(a.sy or 1) + ((b.sy or 1) - (a.sy or 1)) * alpha,
				(a.rot or 0) + ((b.rot or 0) - (a.rot or 0)) * alpha
		end
	end
	return 0, 0, 1, 1, 0
end

local PLUGIN_Z_EXTRA_MAP = {
	RBXFullFacePart = 0.015,
	RBXEyePart = 0.018,
	RBXPupilPart = 0.032,
	RBXLeftPupilPart = 0.0324,
	RBXRightPupilPart = 0.0328,
	RBXLeftEyePart = 0.019,
	RBXRightEyePart = 0.020,
	RBXMouthPart = 0.022,
	RBXExtraPart = 0.036,
	RBXExtraPart_2 = 0.038,
	RBXExtraPart_3 = 0.040,
	RBXExtraPart_4 = 0.042,
	RBXExtraPart_5 = 0.044,
	RBXExtraPart_6 = 0.046,
	RBXExtraPart_7 = 0.048,
	RBXExtraPart_8 = 0.050,
}

local function isPluginTransformMoved(x, y, sx, sy, rot)
	return math.abs(x or 0) > 0.005
		or math.abs(y or 0) > 0.005
		or math.abs((sx or 1) - 1) > 0.01
		or math.abs((sy or 1) - 1) > 0.01
		or math.abs(rot or 0) > 0.005
end

local function applyFaceDataAtTime(head, data, t, updateMotorC0)
	local origDecal = findOriginalFaceDecal(head)
	local origTex = head:GetAttribute("FaceAnim_OrigTexture") or ""
	if origTex == "" and origDecal then origTex = origDecal.Texture end
	local lim = (data.limit_enabled == true)
	local cleanMode = isPluginCleanDecalMode(head)

	local function applyLayer(decalName, partName, motorName, texUrl, x, y, sx, sy, rot)
		if cleanMode then
			if texUrl and texUrl ~= "" and isPluginTransformMoved(x, y, sx, sy, rot) then
				local dec = head:FindFirstChild(decalName)
				if dec and dec:IsA("Decal") then dec.Texture = ""; dec.Transparency = 1 end
				if not findPluginLayerPart(head, partName) or not head:FindFirstChild(motorName) then
					ensurePluginMotorDecalLayer(head, partName, motorName, PLUGIN_Z_EXTRA_MAP[partName] or 0.006)
				end
				updatePluginMotorDecalLayer(head, partName, motorName, texUrl, x, y, sx, sy, lim, rot)
			else
				updatePluginMotorDecalLayer(head, partName, motorName, nil)
				if texUrl and texUrl ~= "" and not head:FindFirstChild(decalName) then
					ensurePluginCleanDecalLayer(head, decalName, 3)
				end
				local dec = head:FindFirstChild(decalName)
				if not dec or not dec:IsA("Decal") then return end
				local hasTex = (texUrl and texUrl ~= "")
				local nextTex = hasTex and texUrl or ""
				local nextTr = hasTex and 0 or 1
				if dec.Texture ~= nextTex then dec.Texture = nextTex end
				if dec.Transparency ~= nextTr then dec.Transparency = nextTr end
			end
		elseif updateMotorC0 == false then
			if texUrl and texUrl ~= "" and (not findPluginLayerPart(head, partName) or not head:FindFirstChild(motorName)) then
				ensurePluginMotorDecalLayer(head, partName, motorName, PLUGIN_Z_EXTRA_MAP[partName] or 0.0035)
			end
			local fp = findPluginLayerPart(head, partName)
			local dec = fp and fp:FindFirstChildOfClass("Decal")
			if not dec then return end
			local hasTex = (texUrl and texUrl ~= "")
			local nextTex = hasTex and texUrl or ""
			local nextTr = hasTex and 0 or 1
			if dec.Texture ~= nextTex then dec.Texture = nextTex end
			if dec.Transparency ~= nextTr then dec.Transparency = nextTr end
		else
			if texUrl and texUrl ~= "" and (not findPluginLayerPart(head, partName) or not head:FindFirstChild(motorName)) then
				ensurePluginMotorDecalLayer(head, partName, motorName, PLUGIN_Z_EXTRA_MAP[partName] or 0.0035)
			end
			updatePluginMotorDecalLayer(head, partName, motorName, texUrl, x, y, sx, sy, lim, rot)
		end
	end

	local function clearSplit()
		applyLayer("RBXEyeDecal", "RBXEyePart", "EyeMotor", nil)
		applyLayer("RBXPupilDecal", "RBXPupilPart", "PupilMotor", nil)
		applyLayer("RBXLeftPupilDecal", "RBXLeftPupilPart", "LeftPupilMotor", nil)
		applyLayer("RBXRightPupilDecal", "RBXRightPupilPart", "RightPupilMotor", nil)
		applyLayer("RBXLeftEyeDecal", "RBXLeftEyePart", "LeftEyeMotor", nil)
		applyLayer("RBXRightEyeDecal", "RBXRightEyePart", "RightEyeMotor", nil)
		applyLayer("RBXMouthDecal", "RBXMouthPart", "MouthMotor", nil)
	end

	local function applySplit()
		local puActive = (data.mode == "PUPIL_EYE")
		if data.mode == "HYBRID" then
			local swCheck = sampleStep(data.layer_switch_keyframes, t)
			puActive = (swCheck ~= nil) and ((tonumber(swCheck.mode) or 0) == 2)
		elseif data.pupil_enabled == true then
			puActive = true
		end
		if data.mode ~= "PUPIL_EYE" and data.mode ~= "HYBRID" and type(data.pupil_enabled_keyframes) == "table" and #data.pupil_enabled_keyframes > 0 then
			local pek = sampleStep(data.pupil_enabled_keyframes, t)
			puActive = (pek ~= nil) and (pek.enabled == true) or false
		end

		local dual
		if puActive then
			dual = false
		elseif type(data.dual_eyes_keyframes) == "table" and #data.dual_eyes_keyframes > 0 then
			local dek = sampleStep(data.dual_eyes_keyframes, t)
			dual = (dek ~= nil and dek.enabled == true)
		else
			dual = (data.dual_eyes == true)
				or (type(data.left_eye_keyframes) == "table" and #data.left_eye_keyframes > 0)
				or (type(data.right_eye_keyframes) == "table" and #data.right_eye_keyframes > 0)
		end
		local ekf = (not dual) and sampleStep(data.eye_keyframes, t) or nil
		local lkf = dual and sampleStep(data.left_eye_keyframes, t) or nil
		local rkf = dual and sampleStep(data.right_eye_keyframes, t) or nil
		local mkf = sampleStep(data.mouth_keyframes, t)
		local pkf = puActive and sampleStep(data.pupil_keyframes, t) or nil
		local lpkf_s = puActive and sampleStep(data.left_pupil_keyframes, t) or nil
		local rpkf_s = puActive and sampleStep(data.right_pupil_keyframes, t) or nil
		local hasE = ekf and ekf.roblox_texture_url and ekf.roblox_texture_url ~= ""
		local hasLE = lkf and lkf.roblox_texture_url and lkf.roblox_texture_url ~= ""
		local hasRE = rkf and rkf.roblox_texture_url and rkf.roblox_texture_url ~= ""
		local hasM = mkf and mkf.roblox_texture_url and mkf.roblox_texture_url ~= ""
		local hasAnyP = (pkf and pkf.roblox_texture_url and pkf.roblox_texture_url ~= "")
			or (lpkf_s and lpkf_s.roblox_texture_url and lpkf_s.roblox_texture_url ~= "")
			or (rpkf_s and rpkf_s.roblox_texture_url and rpkf_s.roblox_texture_url ~= "")
		if not hasE and not hasLE and not hasRE and not hasM and not hasAnyP then
			clearSplit()
			if origDecal then origDecal.Texture = origTex; origDecal.Transparency = 0 end
		else
			if origDecal then origDecal.Transparency = 1 end
			if dual then
				applyLayer("RBXEyeDecal", "RBXEyePart", "EyeMotor", nil)
		applyLayer("RBXPupilDecal", "RBXPupilPart", "PupilMotor", nil)
		applyLayer("RBXLeftPupilDecal", "RBXLeftPupilPart", "LeftPupilMotor", nil)
		applyLayer("RBXRightPupilDecal", "RBXRightPupilPart", "RightPupilMotor", nil)
				if hasLE then
					local lx, ly, lsx, lsy, lrot = sampleTransform(data.left_eye_transforms, t)
					applyLayer("RBXLeftEyeDecal", "RBXLeftEyePart", "LeftEyeMotor", lkf.roblox_texture_url, lx, ly, lsx, lsy, lrot)
					local lpkf = puActive and sampleStep(data.left_pupil_keyframes, t) or nil
					if lpkf and lpkf.roblox_texture_url and lpkf.roblox_texture_url ~= "" then
						local px, py, psx, psy, prot = sampleTransform(data.left_pupil_transforms, t)
						applyLayer("RBXLeftPupilDecal", "RBXLeftPupilPart", "LeftPupilMotor", lpkf.roblox_texture_url, lx + px, ly + py, lsx * psx, lsy * psy, lrot + prot)
					else
						applyLayer("RBXLeftPupilDecal", "RBXLeftPupilPart", "LeftPupilMotor", nil)
					end
				else
					applyLayer("RBXLeftEyeDecal", "RBXLeftEyePart", "LeftEyeMotor", nil)
					applyLayer("RBXLeftPupilDecal", "RBXLeftPupilPart", "LeftPupilMotor", nil)
				end
				if hasRE then
					local rx, ry, rsx, rsy, rrot = sampleTransform(data.right_eye_transforms, t)
					applyLayer("RBXRightEyeDecal", "RBXRightEyePart", "RightEyeMotor", rkf.roblox_texture_url, rx, ry, rsx, rsy, rrot)
					local rpkf = puActive and sampleStep(data.right_pupil_keyframes, t) or nil
					if rpkf and rpkf.roblox_texture_url and rpkf.roblox_texture_url ~= "" then
						local px, py, psx, psy, prot = sampleTransform(data.right_pupil_transforms, t)
						applyLayer("RBXRightPupilDecal", "RBXRightPupilPart", "RightPupilMotor", rpkf.roblox_texture_url, rx + px, ry + py, rsx * psx, rsy * psy, rrot + prot)
					else
						applyLayer("RBXRightPupilDecal", "RBXRightPupilPart", "RightPupilMotor", nil)
					end
				else
					applyLayer("RBXRightEyeDecal", "RBXRightEyePart", "RightEyeMotor", nil)
					applyLayer("RBXRightPupilDecal", "RBXRightPupilPart", "RightPupilMotor", nil)
				end
			else
				applyLayer("RBXLeftEyeDecal", "RBXLeftEyePart", "LeftEyeMotor", nil)
				applyLayer("RBXRightEyeDecal", "RBXRightEyePart", "RightEyeMotor", nil)
				local ex, ey, esx, esy, erot = sampleTransform(data.eye_transforms, t)
				if hasE then
					applyLayer("RBXEyeDecal", "RBXEyePart", "EyeMotor", ekf.roblox_texture_url, ex, ey, esx, esy, erot)
				else
					applyLayer("RBXEyeDecal", "RBXEyePart", "EyeMotor", nil)
				end
				if puActive then
					if pkf and pkf.roblox_texture_url and pkf.roblox_texture_url ~= "" then
						local px, py, psx, psy, prot = sampleTransform(data.pupil_transforms, t)
						applyLayer("RBXPupilDecal", "RBXPupilPart", "PupilMotor", pkf.roblox_texture_url, ex + px, ey + py, psx, psy, erot + prot)
					else
						applyLayer("RBXPupilDecal", "RBXPupilPart", "PupilMotor", nil)
					end
					if lpkf_s and lpkf_s.roblox_texture_url and lpkf_s.roblox_texture_url ~= "" then
						local px, py, psx, psy, prot = sampleTransform(data.left_pupil_transforms, t)
						applyLayer("RBXLeftPupilDecal", "RBXLeftPupilPart", "LeftPupilMotor", lpkf_s.roblox_texture_url, ex + px, ey + py, psx, psy, erot + prot)
					else
						applyLayer("RBXLeftPupilDecal", "RBXLeftPupilPart", "LeftPupilMotor", nil)
					end
					if rpkf_s and rpkf_s.roblox_texture_url and rpkf_s.roblox_texture_url ~= "" then
						local px, py, psx, psy, prot = sampleTransform(data.right_pupil_transforms, t)
						applyLayer("RBXRightPupilDecal", "RBXRightPupilPart", "RightPupilMotor", rpkf_s.roblox_texture_url, ex + px, ey + py, psx, psy, erot + prot)
					else
						applyLayer("RBXRightPupilDecal", "RBXRightPupilPart", "RightPupilMotor", nil)
					end
				else
					applyLayer("RBXPupilDecal", "RBXPupilPart", "PupilMotor", nil)
					applyLayer("RBXLeftPupilDecal", "RBXLeftPupilPart", "LeftPupilMotor", nil)
					applyLayer("RBXRightPupilDecal", "RBXRightPupilPart", "RightPupilMotor", nil)
				end
			end
			if hasM then
				local mx, my, msx, msy, mrot = sampleTransform(data.mouth_transforms, t)
				applyLayer("RBXMouthDecal", "RBXMouthPart", "MouthMotor", mkf.roblox_texture_url, mx, my, msx, msy, mrot)
			else
				applyLayer("RBXMouthDecal", "RBXMouthPart", "MouthMotor", nil)
			end
		end
	end

	if data.mode == "FULL" then
		clearSplit()
		local kf = sampleStep(data.face_keyframes, t)
		local fx, fy, fsx, fsy, frot = sampleTransform(data.face_transforms, t)
		if kf and kf.roblox_texture_url and kf.roblox_texture_url ~= "" then
			if origDecal then origDecal.Transparency = 1 end
			applyLayer("RBXFullFaceDecal", "RBXFullFacePart", "FullFaceMotor", kf.roblox_texture_url, fx, fy, fsx, fsy, frot)
		elseif isPluginTransformMoved(fx, fy, fsx, fsy, frot) and origTex ~= "" then
			if origDecal then origDecal.Transparency = 1 end
			applyLayer("RBXFullFaceDecal", "RBXFullFacePart", "FullFaceMotor", origTex, fx, fy, fsx, fsy, frot)
		else
			applyLayer("RBXFullFaceDecal", "RBXFullFacePart", "FullFaceMotor", nil)
			if origDecal then origDecal.Texture = origTex; origDecal.Transparency = 0 end
		end
	elseif data.mode == "HYBRID" then
		local sw = sampleStep(data.layer_switch_keyframes, t)
		local useSplit
		if sw and sw.mode ~= nil then
			useSplit = (tonumber(sw.mode) or 0) >= 1
		else
			local kfCheck = sampleStep(data.face_keyframes, t)
			useSplit = not (kfCheck and kfCheck.roblox_texture_url and kfCheck.roblox_texture_url ~= "")
		end

		if not useSplit then
			clearSplit()
			local kf = sampleStep(data.face_keyframes, t)
			local fx, fy, fsx, fsy, frot = sampleTransform(data.face_transforms, t)
			if kf and kf.roblox_texture_url and kf.roblox_texture_url ~= "" then
				if origDecal then origDecal.Transparency = 1 end
				applyLayer("RBXFullFaceDecal", "RBXFullFacePart", "FullFaceMotor", kf.roblox_texture_url, fx, fy, fsx, fsy, frot)
			elseif isPluginTransformMoved(fx, fy, fsx, fsy, frot) and origTex ~= "" then
				if origDecal then origDecal.Transparency = 1 end
				applyLayer("RBXFullFaceDecal", "RBXFullFacePart", "FullFaceMotor", origTex, fx, fy, fsx, fsy, frot)
			else
				applyLayer("RBXFullFaceDecal", "RBXFullFacePart", "FullFaceMotor", nil)
				if origDecal then origDecal.Texture = origTex; origDecal.Transparency = 0 end
			end
		else
			applyLayer("RBXFullFaceDecal", "RBXFullFacePart", "FullFaceMotor", nil)
			applySplit()
		end
	else
		applyLayer("RBXFullFaceDecal", "RBXFullFacePart", "FullFaceMotor", nil)
		applySplit()
	end

	-- Pro Extra / FX Layers (supports 1..N dynamic layers!)
	local exActive = (data.extra_enabled == true)
	if type(data.extra_enabled_keyframes) == "table" and #data.extra_enabled_keyframes > 0 then
		local exk = sampleStep(data.extra_enabled_keyframes, t)
		exActive = (exk ~= nil) and (exk.enabled == true) or false
	end
	if type(data.extra_layers) == "table" and #data.extra_layers > 0 then
		for _, exLyr in ipairs(data.extra_layers) do
			local idx = tonumber(exLyr.index) or 1
			local pName = (idx == 1) and "RBXExtraPart" or ("RBXExtraPart_" .. idx)
			local mName = (idx == 1) and "ExtraMotor" or ("ExtraMotor_" .. idx)
			local dName = (idx == 1) and "RBXExtraDecal" or ("RBXExtraDecal_" .. idx)
			local xkf = exActive and sampleStep(exLyr.keyframes, t) or nil
			if xkf and xkf.roblox_texture_url and xkf.roblox_texture_url ~= "" then
				local xx, xy, xsx, xsy, xrot = sampleTransform(exLyr.transforms, t)
				applyLayer(dName, pName, mName, xkf.roblox_texture_url, xx, xy, xsx, xsy, xrot)
			else
				applyLayer(dName, pName, mName, nil)
			end
		end
	else
		local xkf = exActive and sampleStep(data.extra_keyframes, t) or nil
		if xkf and xkf.roblox_texture_url and xkf.roblox_texture_url ~= "" then
			local xx, xy, xsx, xsy, xrot = sampleTransform(data.extra_transforms, t)
			applyLayer("RBXExtraDecal", "RBXExtraPart", "ExtraMotor", xkf.roblox_texture_url, xx, xy, xsx, xsy, xrot)
		else
			applyLayer("RBXExtraDecal", "RBXExtraPart", "ExtraMotor", nil)
		end
	end
end

-- ============================================================================
-- CARD 3: NATIVE MOON ANIMATOR 2 EXPORTER & MOON -> CUTSCENE CONVERTER
-- (Preserves existing Rig/Body/Camera tracks; uses dynamic live Explorer paths!)
-- ============================================================================
local MOON_FPS = 60

local function buildMoonInstancePath(inst)
	local names, types = {}, {}
	local cur = inst
	while cur do
		table.insert(names, 1, (cur == game) and "game" or cur.Name)
		table.insert(types, 1, cur.ClassName)
		cur = cur.Parent
	end
	return names, types
end

local function pathsEqual(a, b)
	if type(a) ~= "table" or type(b) ~= "table" or #a ~= #b then return false end
	for i = 1, #a do
		if a[i] ~= b[i] then return false end
	end
	return true
end

local function ensureMoonSavesFolder()
	local folder = ServerStorage:FindFirstChild("MoonAnimator2Saves")
	if not folder then
		folder = Instance.new("Folder")
		folder.Name = "MoonAnimator2Saves"
		folder.Parent = ServerStorage
	end
	return folder
end

local function decodeOrInitMoonDoc(saveVal)
	local ok, doc = pcall(function() return HttpService:JSONDecode(saveVal.Value) end)
	if not ok or type(doc) ~= "table" then
		doc = {}
	end
	if type(doc.Information) ~= "table" then
		doc.Information = {
			Created = os.time(),
			Modified = os.time(),
			ExportPriority = "Action",
			Length = 300,
			Looped = false,
		}
	end
	if type(doc.Items) ~= "table" then
		doc.Items = {}
	end
	return doc
end

local function findOrAddMoonItem(doc, inst, itemType)
	local names, types = buildMoonInstancePath(inst)
	for i, item in ipairs(doc.Items) do
		if type(item) == "table" and type(item.Path) == "table" and pathsEqual(item.Path.InstanceNames, names) then
			item.Path.InstanceTypes = types
			item.Path.ItemType = itemType
			return i
		end
	end
	table.insert(doc.Items, {
		Path = {
			InstanceNames = names,
			InstanceTypes = types,
			ItemType = itemType,
		},
	})
	return #doc.Items
end

local function writeMoonPropertyTrack(saveVal, itemIdx, propName, valueClass, defaultVal, keys, easeType)
	local idxName = tostring(itemIdx)
	local itemFolder = saveVal:FindFirstChild(idxName)
	if not itemFolder then
		itemFolder = Instance.new("Folder")
		itemFolder.Name = idxName
		itemFolder.Parent = saveVal
	end
	local oldTrack = itemFolder:FindFirstChild(propName)
	if oldTrack then oldTrack:Destroy() end

	local trackFolder = Instance.new("Folder")
	trackFolder.Name = propName
	trackFolder.Parent = itemFolder

	local defVal = Instance.new(valueClass)
	defVal.Name = "default"
	defVal.Value = defaultVal
	defVal.Parent = trackFolder

	local maxTick = 0
	for _, k in ipairs(keys) do
		local tickNum = math.max(0, math.floor(k.tick + 0.5))
		if tickNum > maxTick then maxTick = tickNum end
		local tickStr = tostring(tickNum)
		local existing = trackFolder:FindFirstChild(tickStr)
		if existing then existing:Destroy() end

		local kfFolder = Instance.new("Folder")
		kfFolder.Name = tickStr
		kfFolder.Parent = trackFolder

		local vals = Instance.new("Folder")
		vals.Name = "Values"
		vals.Parent = kfFolder

		local v0 = Instance.new(valueClass)
		v0.Name = "0"
		v0.Value = k.val
		v0.Parent = vals

		local eases = Instance.new("Folder")
		eases.Name = "Eases"
		eases.Parent = kfFolder

		local e0 = Instance.new("Folder")
		e0.Name = "0"
		e0.Parent = eases

		local eType = Instance.new("StringValue")
		eType.Name = "Type"
		eType.Value = easeType or "Constant"
		eType.Parent = e0
	end
	return maxTick
end

local function resolveTargetDecalForChannel(head, channelKey)
	if isPluginCleanDecalMode(head) then
		local map = { face = "RBXFullFaceDecal", eye = "RBXEyeDecal", mouth = "RBXMouthDecal" }
		return head:FindFirstChild(map[channelKey])
	else
		local map = { face = "RBXFullFacePart", eye = "RBXEyePart", mouth = "RBXMouthPart" }
		local fp = findPluginLayerPart(head, map[channelKey])
		return fp and fp:FindFirstChildOfClass("Decal")
	end
end

-- ============================================================================
-- ECLIPSE ANIMATOR INTEGRATION (Bind Body Anim + Inject FaceKeys/FaceChannels)
-- ============================================================================
local function findEclipseRigFolder(saveFolder, preferredRigName)
	local rigs = saveFolder and saveFolder:FindFirstChild("Rigs")
	if not rigs then return nil end
	local fallback = nil
	for _, rf in ipairs(rigs:GetChildren()) do
		if rf:IsA("Folder") and rf:FindFirstChild("Animation") then
			local isCam = rf.Name:sub(1, 9) == "Camera - "
			local rigClass = rf:GetAttribute("RigClass")
			if preferredRigName and rf.Name == preferredRigName then
				return rf
			end
			if not isCam and (rigClass == "Model" or rigClass == nil) then
				if not fallback then fallback = rf end
			end
		end
	end
	return fallback
end

eclipseRefreshBtn.MouseButton1Click:Connect(function()
	refreshEclipseSaves(getSelectedEclipseSave())
end)

eclipseNextBtn.MouseButton1Click:Connect(function()
	if #eclipseSavesList == 0 then
		refreshEclipseSaves()
	end
	if #eclipseSavesList > 0 then
		eclipseSaveIndex = (eclipseSaveIndex % #eclipseSavesList) + 1
		refreshEclipseSaves(eclipseSavesList[eclipseSaveIndex])
	end
end)

eclipseBindBtn.MouseButton1Click:Connect(function()
	refreshEclipseSaves(getSelectedEclipseSave())
	local saveFolder = getSelectedEclipseSave()
	if not saveFolder then
		setStatus(L("err_eclipse_none"), C.amber)
		return
	end
	local _, rigModel = findHeadFromSelection()
	local rigFolder = findEclipseRigFolder(saveFolder, rigModel and rigModel.Name or nil)
	if not rigFolder then
		setStatus(L("err_eclipse_norig"), C.red)
		return
	end
	local anim = rigFolder:FindFirstChild("Animation")
	if not anim or not anim:IsA("KeyframeSequence") then
		setStatus(L("err_eclipse_norig"), C.red)
		return
	end
	boundBodyKfs = anim
	updateBoundKfsLabel()
	setStatus(string.format(L("ok_eclipse_bind"), saveFolder.Name, rigFolder.Name, #anim:GetKeyframes()), C.green)
end)

function C.runSafe(tag, fn)
	local ok, err = xpcall(fn, function(e)
		return tostring(e) .. "\n" .. debug.traceback("", 2)
	end)
	if not ok then
		local firstLine = tostring(err):match("^([^\r\n]+)") or tostring(err)
		warn(string.format("[KanirFace ERROR] %s: %s", tostring(tag), tostring(err)))
		setStatus(string.format("[%s ERROR] %s (see Output)", tostring(tag), firstLine), C.red)
	end
end

eclipseInjectBtn.MouseButton1Click:Connect(function()
	local function _doInject()
	C.runSafe("Eclipse", function()
	local fromSavedPack = C.activeSavedPackName
	stopPreview(true)
	refreshEclipseSaves(getSelectedEclipseSave())
	local saveFolder = getSelectedEclipseSave()
	if not saveFolder then
		setStatus(L("err_eclipse_none"), C.amber)
		return
	end

	local data = loadFaceData()
	if not data then
		setStatus(L("err_json"), C.red)
		return
	end

	local head, rigModel = findHeadFromSelection()
	local rigFolder = findEclipseRigFolder(saveFolder, rigModel and rigModel.Name or nil)
	if not rigFolder then
		setStatus(L("err_eclipse_norig"), C.red)
		return
	end

	local anim = rigFolder:FindFirstChild("Animation")
	if not anim or not anim:IsA("KeyframeSequence") then
		setStatus(L("err_eclipse_norig"), C.red)
		return
	end

	-- Resolve Rig Head from Eclipse Rig ObjectValue if selection wasn't on the Rig
	if not head then
		local rObj = rigFolder:FindFirstChild("Rig")
		if rObj and rObj:IsA("ObjectValue") and rObj.Value then
			rigModel = rObj.Value
			head = rigModel:FindFirstChild("Head")
		end
	end
	if head and ensurePluginExtraLayersFromData then
		ensurePluginExtraLayersFromData(head, data)
	end
	if not head then
		setStatus(L("err_no_head"), C.red)
		return
	end

	local eclipseFps = tonumber(saveFolder:GetAttribute("FPS")) or 60
	local lim = (data.limit_enabled == true)
	local isFull = (data.mode == "FULL")

	local function trackHasMove(tfList)
		if type(tfList) ~= "table" then return false end
		for _, k in ipairs(tfList) do
			if isPluginTransformMoved(k.x, k.y, k.sx, k.sy, k.rot) then return true end
		end
		return false
	end

	local anyMove = (isFull and trackHasMove(data.face_transforms))
		or ((not isFull) and (trackHasMove(data.eye_transforms) or trackHasMove(data.mouth_transforms)))

	-- Determine original face texture
	local origDecal = findOriginalFaceDecal(head)
	local origTex = head:GetAttribute("FaceAnim_OrigTexture") or (origDecal and origDecal.Texture or "")
	if origTex == "" then origTex = "rbxasset://textures/face.png" end

	-- Helper: build Eclipse RigGamePath JSON
	local function buildEclipseGamePath(inst)
		local chain = {}
		local cur = inst
		while cur and cur ~= game do
			local idx = 1
			if cur.Parent then
				local n = 0
				for _, sib in ipairs(cur.Parent:GetChildren()) do
					if sib.ClassName == cur.ClassName and sib.Name == cur.Name then
						n += 1
						if sib == cur then idx = n; break end
					end
				end
			end
			table.insert(chain, 1, { class = cur.ClassName, name = cur.Name, index = idx })
			cur = cur.Parent
		end
		return HttpService:JSONEncode(chain)
	end

	-- Helper: encode EclipseProperties payload (matches Eclipse's exact json-chunks-v1 schema)
	local function buildEclipsePropJson(propId, defaultVal, keyEntries, easeStyle)
		local keyPairs = {}
		for _, ke in ipairs(keyEntries) do
			local f = math.max(0, math.floor(ke.frame + 0.5))
			local t = f / eclipseFps
			table.insert(keyPairs, {
				f,
				{
					t = "table",
					v = {
						{ "Amplitude", 1 },
						{ "Authored", true },
						{ "BezierPoints", { t = "table", v = { { 1, 0.42 }, { 2, 0 }, { 3, 0.58 }, { 4, 1 } } } },
						{ "C0", { t = "cf", v = { 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1 } } },
						{ "EasingDirection", "Automatic" },
						{ "EasingStyle", easeStyle or "Constant" },
						{ "Frame", f },
						{ "HandleType", "AutoClamped" },
						{ "Overshoot", 1.70158 },
						{ "Parented", true },
						{ "Period", 0.3 },
						{ "Position", { t = "v3", v = { 0, 0, 0 } } },
						{ "PropertyValue", ke.val },
						{ "QuaternionInterpolationVersion", 2 },
						{ "Rotation", { t = "cf", v = { 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1 } } },
						{ "Time", t },
					},
				},
			})
		end
		local payload = {
			t = "table",
			v = {
				{ "partChoices", { t = "table", v = {} } },
				{
					"tracks",
					{
						t = "table",
						v = {
							{
								1,
								{
									t = "table",
									v = {
										{ "default", defaultVal },
										{ "disabled", false },
										{ "enabled", true },
										{ "id", propId },
										{ "keys", { t = "table", v = keyPairs } },
									},
								},
							},
						},
					},
				},
				{ "version", 1 },
			},
		}
		local raw = HttpService:JSONEncode(payload)
		return raw
	end

	-- Helper: upsert a Property Rig entry under saveFolder.Rigs for a Decal/Part
	local function upsertEclipsePropRig(targetInst, rigLabel, propId, defaultVal, keyEntries, easeStyle)
		local rigsFolder = saveFolder:FindFirstChild("Rigs")
		if not rigsFolder then return end
		local targetRF = nil
		local maxOrder = 0
		for _, rf in ipairs(rigsFolder:GetChildren()) do
			local ord = tonumber(rf:GetAttribute("Order")) or 0
			if ord > maxOrder then maxOrder = ord end
			local ro = rf:FindFirstChild("Rig")
			if ro and ro:IsA("ObjectValue") and ro.Value == targetInst then
				targetRF = rf
			end
		end
		if not targetRF then
			targetRF = Instance.new("Folder")
			targetRF.Name = rigLabel
			targetRF:SetAttribute("RigClass", targetInst.ClassName)
			targetRF:SetAttribute("RigId", HttpService:GenerateGUID(false):lower())
			targetRF:SetAttribute("Order", maxOrder + 1)
			targetRF:SetAttribute("RigName", rigLabel)
			targetRF.Parent = rigsFolder

			local ro = Instance.new("ObjectValue")
			ro.Name = "Rig"
			ro.Value = targetInst
			ro.Parent = targetRF

			local rgp = Instance.new("StringValue")
			rgp.Name = "RigGamePath"
			rgp.Value = buildEclipseGamePath(targetInst)
			rgp.Parent = targetRF
		end
		targetRF:SetAttribute("EclipseAuthoredKeyCount", #keyEntries)

		local pAnim = targetRF:FindFirstChild("Animation")
		if not pAnim then
			pAnim = Instance.new("KeyframeSequence")
			pAnim.Name = "Animation"
			pAnim.Parent = targetRF
		end
		local ep = pAnim:FindFirstChild("EclipseProperties")
		if not ep then
			ep = Instance.new("Folder")
			ep.Name = "EclipseProperties"
			ep.Parent = pAnim
		end
		for _, c in ipairs(ep:GetChildren()) do c:Destroy() end

		local rawJson = buildEclipsePropJson(propId, defaultVal, keyEntries, easeStyle or "Bezier")
		local chunkSize = 160000
		local cIdx = 0
		local pos = 1
		while pos <= #rawJson do
			cIdx += 1
			local chunk = Instance.new("StringValue")
			chunk.Name = string.format("%06d", cIdx)
			chunk.Value = string.sub(rawJson, pos, pos + chunkSize - 1)
			chunk.Parent = ep
			pos += chunkSize
		end
		ep:SetAttribute("ChunkCount", cIdx)
		ep:SetAttribute("Encoding", "json-chunks-v1")
		ep:SetAttribute("Bytes", #rawJson)
	end

	-- Helper: expand transform spans where BOTH yaw (x) and 2D roll (rot) change simultaneously so Eclipse's
	-- 3D Euler/Quaternion interpolation NEVER tilts the face plane into the head between keyframes!
	local function buildDenseEclipseTransformList(tfList)
		if type(tfList) ~= "table" or #tfList == 0 then return {} end
		local sorted = {}
		for _, k in ipairs(tfList) do table.insert(sorted, k) end
		table.sort(sorted, function(a, b) return (tonumber(a.time_sec) or 0) < (tonumber(b.time_sec) or 0) end)

		local out = {}
		local lastFrame = -1
		local function pushSample(frameNum, tSec, nx, ny, rot, sx, sy)
			if frameNum == lastFrame and #out > 0 then
				out[#out] = { frameNum = frameNum, time_sec = tSec, x = nx, y = ny, rot = rot, sx = sx, sy = sy }
				return
			end
			lastFrame = frameNum
			table.insert(out, { frameNum = frameNum, time_sec = tSec, x = nx, y = ny, rot = rot, sx = sx, sy = sy })
		end

		for i = 1, #sorted do
			local a = sorted[i]
			local tA = tonumber(a.time_sec) or 0
			local fA = math.max(0, math.floor(tA * eclipseFps + 0.5))
			local nxA = tonumber(a.x) or 0
			local nyA = tonumber(a.y) or 0
			local rotA = tonumber(a.rot) or 0
			local sxA = tonumber(a.sx) or 1
			local syA = tonumber(a.sy) or 1
			if lim then
				nxA = clamp(nxA, -LIMIT_X, LIMIT_X)
				nyA = clamp(nyA, -LIMIT_Y, LIMIT_Y)
			end
			pushSample(fA, tA, nxA, nyA, rotA, sxA, syA)

			if i < #sorted then
				local b = sorted[i + 1]
				local tB = tonumber(b.time_sec) or 0
				local fB = math.max(0, math.floor(tB * eclipseFps + 0.5))
				local nxB = tonumber(b.x) or 0
				local nyB = tonumber(b.y) or 0
				local rotB = tonumber(b.rot) or 0
				local sxB = tonumber(b.sx) or 1
				local syB = tonumber(b.sy) or 1
				if lim then
					nxB = clamp(nxB, -LIMIT_X, LIMIT_X)
					nyB = clamp(nyB, -LIMIT_Y, LIMIT_Y)
				end
				local yawA, yawB = nxA * 1.48, nxB * 1.48
				local hasCombined = (math.abs(yawA) > 0.02 or math.abs(yawB) > 0.02)
					and (math.abs(rotA) > 0.02 or math.abs(rotB) > 0.02)
				local angSpan = math.abs(yawB - yawA) + math.abs(rotB - rotA)
				if hasCombined and angSpan > 0.14 and (fB - fA) > 1 then
					local steps = math.min(fB - fA, math.max(2, math.ceil(angSpan / 0.14)))
					for s = 1, steps - 1 do
						local fMid = math.floor(fA + (fB - fA) * (s / steps) + 0.5)
						if fMid > lastFrame and fMid < fB then
							local u = (fMid - fA) / (fB - fA)
							pushSample(
								fMid,
								fMid / eclipseFps,
								nxA + (nxB - nxA) * u,
								nyA + (nyB - nyA) * u,
								rotA + (rotB - rotA) * u,
								sxA + (sxB - sxA) * u,
								syA + (syB - syA) * u
							)
						end
					end
				end
			end
		end
		return out
	end

	-- Helper: non-destructively inject R6 Motor6D Poses (RBXFullFacePart / RBXEyePart / RBXMouthPart) into Rig's Animation KFS
	local function injectMotorPosesIntoEclipseKfs(partName, tfList)
		local dense = buildDenseEclipseTransformList(tfList)
		if #dense == 0 then return 0 end
		local mesh = head:FindFirstChildOfClass("SpecialMesh")
		local yScale = (mesh and mesh.Scale.Y) or 1.0
		local headH = head.Size.Y * yScale

		local existingKfs = anim:GetKeyframes()
		local function findOrCreateKfAtTime(tSec)
			for _, kf in ipairs(existingKfs) do
				if math.abs(kf.Time - tSec) < 0.002 then return kf end
			end
			local nkf = Instance.new("Keyframe")
			nkf.Time = tSec
			nkf.Parent = anim
			table.insert(existingKfs, nkf)
			return nkf
		end

		local isR15Rig = (rigModel:FindFirstChild("UpperTorso") ~= nil or rigModel:FindFirstChild("LowerTorso") ~= nil)
		local count = 0
		for _, k in ipairs(dense) do
			local tSec = k.time_sec
			local yaw = k.x * 1.48
			local yPos = k.y * headH * 0.85
			local roll = k.rot
			local cf = CFrame.Angles(0, yaw, 0) * CFrame.new(0, yPos, 0) * CFrame.Angles(0, 0, roll)

			local kf = findOrCreateKfAtTime(tSec)
			local rootPose = kf:FindFirstChild("HumanoidRootPart")
			if not rootPose then
				rootPose = Instance.new("Pose")
				rootPose.Name = "HumanoidRootPart"
				rootPose.Weight = 0
				rootPose.Parent = kf
			end
			local headParentPose
			if isR15Rig then
				local lt = rootPose:FindFirstChild("LowerTorso")
				if not lt then
					lt = Instance.new("Pose")
					lt.Name = "LowerTorso"
					lt.Weight = 0
					lt.Parent = rootPose
				end
				local ut = lt:FindFirstChild("UpperTorso")
				if not ut then
					ut = Instance.new("Pose")
					ut.Name = "UpperTorso"
					ut.Weight = 0
					ut.Parent = lt
				end
				headParentPose = ut
			else
				local torsoPose = rootPose:FindFirstChild("Torso")
				if not torsoPose then
					torsoPose = Instance.new("Pose")
					torsoPose.Name = "Torso"
					torsoPose.Weight = 0
					torsoPose.Parent = rootPose
				end
				headParentPose = torsoPose
			end
			local headPose = headParentPose:FindFirstChild("Head")
			if not headPose then
				headPose = Instance.new("Pose")
				headPose.Name = "Head"
				headPose.Weight = 0
				headPose.Parent = headParentPose
			end
			local fPose = headPose:FindFirstChild(partName)
			if not fPose then
				fPose = Instance.new("Pose")
				fPose.Name = partName
				fPose.Parent = headPose
			end
			fPose.Weight = 1
			fPose.CFrame = cf
			fPose:SetAttribute("EclipseAuthored", true)
			count += 1
		end
		return count
	end

	-- Helper: also patch EclipseKeyframeData (if Eclipse already cached tracks in JSON)
	local function patchEclipseKeyframeData(partName, tfList)
		local ekd = anim:FindFirstChild("EclipseKeyframeData")
		local dense = buildDenseEclipseTransformList(tfList)
		if not ekd or #dense == 0 then return end
		-- Concatenate chunks in numeric order
		local chunks = {}
		for _, ch in ipairs(ekd:GetChildren()) do
			if ch:IsA("StringValue") then table.insert(chunks, ch) end
		end
		table.sort(chunks, function(a, b) return a.Name < b.Name end)
		if #chunks == 0 then return end
		-- Decode EACH chunk individually (Eclipse stores multi-chunk saves as separate zbase64 buffer JSONs!)
		local joinedParts = {}
		for _, ch in ipairs(chunks) do
			local okC, cVal = pcall(function() return HttpService:JSONDecode(ch.Value) end)
			if okC and typeof(cVal) == "buffer" then
				table.insert(joinedParts, buffer.tostring(cVal))
			else
				table.insert(joinedParts, ch.Value)
			end
		end
		local joined = table.concat(joinedParts)
		local okDec, decoded = pcall(function() return HttpService:JSONDecode(joined) end)
		if not okDec then return end
		if typeof(decoded) == "buffer" then
			local ok2, d2 = pcall(function() return HttpService:JSONDecode(buffer.tostring(decoded)) end)
			if not ok2 or type(d2) ~= "table" then return end
			decoded = d2
		end
		if type(decoded) ~= "table" or type(decoded.tracks) ~= "table" then return end

		local mesh = head:FindFirstChildOfClass("SpecialMesh")
		local yScale = (mesh and mesh.Scale.Y) or 1.0
		local headH = head.Size.Y * yScale

		local newKeys = {}
		local prevRxDeg, prevRyDeg, prevRzDeg = nil, nil, nil
		local prevQW, prevQX, prevQY, prevQZ = nil, nil, nil, nil
		local function unwrapDeg(val, prev)
			if prev == nil then return val end
			while val - prev > 180 do val -= 360 end
			while val - prev < -180 do val += 360 end
			return val
		end

		for _, k in ipairs(dense) do
			local frameNum = k.frameNum
			local yaw = k.x * 1.48
			local yPos = k.y * headH * 0.85
			local roll = k.rot
			local sx = k.sx
			local sy = k.sy
			local cf = CFrame.Angles(0, yaw, 0) * CFrame.new(0, yPos, 0) * CFrame.Angles(0, 0, roll)
			local c0Arr = { cf:GetComponents() }
			local cy, sy_q = math.cos(yaw * 0.5), math.sin(yaw * 0.5)
			local cz, sz_q = math.cos(roll * 0.5), math.sin(roll * 0.5)
			local qW = cy * cz
			local qX = sy_q * sz_q
			local qY = sy_q * cz
			local qZ = cy * sz_q
			if prevQW ~= nil and (qW * prevQW + qX * prevQX + qY * prevQY + qZ * prevQZ) < 0 then
				qW, qX, qY, qZ = -qW, -qX, -qY, -qZ
			end
			prevQW, prevQX, prevQY, prevQZ = qW, qX, qY, qZ

			-- CRITICAL: Eclipse GraphCurves "RotationOrder"="XYZ" evaluates Rz(rot_z) * Ry(rot_y) * Rx(rot_x),
			-- which corresponds to Roblox's Enum.RotationOrder.ZYX (NOT ToEulerAnglesXYZ)!
			local eRx, eRy, eRz = cf:ToEulerAngles(Enum.RotationOrder.ZYX)
			local rotXDeg = unwrapDeg(math.deg(eRx), prevRxDeg)
			local rotYDeg = unwrapDeg(math.deg(eRy), prevRyDeg)
			local rotZDeg = unwrapDeg(math.deg(eRz), prevRzDeg)
			prevRxDeg, prevRyDeg, prevRzDeg = rotXDeg, rotYDeg, rotZDeg

			table.insert(newKeys, {
				frame = frameNum,
				data = {
					T = {
						"Amplitude", 1,
						"Authored", true,
						"BezierPoints", { T = { 1, 0.42, 2, 0, 3, 0.58, 4, 1 } },
						"C0", { C = c0Arr },
						"Channels", {
							T = {
								"loc_x", { T = { "Value", 0 } },
								"loc_y", { T = { "Value", yPos } },
								"loc_z", { T = { "Value", 0 } },
								"qrot_w", { T = { "Value", qW } },
								"qrot_x", { T = { "Value", qX } },
								"qrot_y", { T = { "Value", qY } },
								"qrot_z", { T = { "Value", qZ } },
								"scale_x", { T = { "Value", sx } },
								"scale_y", { T = { "Value", sy } },
								"scale_z", { T = { "Value", 1 } },
							},
						},
						"EasingDirection", "Automatic",
						"EasingStyle", "Bezier",
						"Frame", frameNum,
						"GraphCurves", {
							T = {
								"rot_x", { T = { "HandleType", "AutoClamped", "Interpolation", "Bezier", "RotationOrder", "XYZ", "Value", rotXDeg } },
								"rot_y", { T = { "HandleType", "AutoClamped", "Interpolation", "Bezier", "RotationOrder", "XYZ", "Value", rotYDeg } },
								"rot_z", { T = { "HandleType", "AutoClamped", "Interpolation", "Bezier", "RotationOrder", "XYZ", "Value", rotZDeg } },
							},
						},
						"HandleType", "AutoClamped",
						"Overshoot", 1.70158,
						"Parented", true,
						"Period", 0.3,
						"QuaternionInterpolationVersion", 2,
						"Time", frameNum / eclipseFps,
						"WholePoseScale", { T = { "scale_x", sx, "scale_y", sy, "scale_z", 1 } },
					},
				},
			})
		end
		table.sort(newKeys, function(a, b) return a.frame < b.frame end)

		local patched = false
		for _, tr in ipairs(decoded.tracks) do
			if type(tr.path) == "table" and tr.path[1] and tr.path[1].name == partName then
				tr.keys = newKeys
				patched = true
				break
			end
		end
		if patched then
			local outJson = HttpService:JSONEncode(decoded)
			for _, ch in ipairs(ekd:GetChildren()) do ch:Destroy() end
			-- Split large EclipseKeyframeData (>160 KB) into valid plain chunks so StringValue 200 KB limit is never hit!
			local chunkSize = 160000
			local cIdx = 0
			local pos = 1
			while pos <= #outJson do
				cIdx += 1
				local sv = Instance.new("StringValue")
				sv.Name = string.format("%06d", cIdx)
				sv.Value = string.sub(outJson, pos, pos + chunkSize - 1)
				sv.Parent = ekd
				pos += chunkSize
			end
			ekd:SetAttribute("ChunkCount", cIdx)
			ekd:SetAttribute("Encoding", "json-chunks-v1")
			ekd:SetAttribute("Bytes", #outJson)
		end
	end

	-- Disable Eclipse's static Face overlay when using Properties + Motor6D (avoids double face!)
	local ev = anim:FindFirstChild("EclipseEvents")
	if ev then
		ev:SetAttribute("FacesEnabled", false)
		ev:SetAttribute("Revision", DateTime.now().UnixTimestampMillis)
	end

	local totalKeys = 0
	local activeFrames = {}
	local CH_MAP = {
		face = { decal = "RBXFullFaceDecal", part = "RBXFullFacePart", motor = "FullFaceMotor", zExtra = 0.015, label = "RBXFullFace" },
		eye = { decal = "RBXEyeDecal", part = "RBXEyePart", motor = "EyeMotor", zExtra = 0.018, label = "RBXEyes" },
		left_eye = { decal = "RBXLeftEyeDecal", part = "RBXLeftEyePart", motor = "LeftEyeMotor", zExtra = 0.019, label = "RBXLeftEye" },
		right_eye = { decal = "RBXRightEyeDecal", part = "RBXRightEyePart", motor = "RightEyeMotor", zExtra = 0.020, label = "RBXRightEye" },
		pupil = { decal = "RBXPupilDecal", part = "RBXPupilPart", motor = "PupilMotor", zExtra = 0.032, label = "RBXPupil" },
		left_pupil = { decal = "RBXLeftPupilDecal", part = "RBXLeftPupilPart", motor = "LeftPupilMotor", zExtra = 0.0324, label = "RBXLeftPupil" },
		right_pupil = { decal = "RBXRightPupilDecal", part = "RBXRightPupilPart", motor = "RightPupilMotor", zExtra = 0.0328, label = "RBXRightPupil" },
		mouth = { decal = "RBXMouthDecal", part = "RBXMouthPart", motor = "MouthMotor", zExtra = 0.022, label = "RBXMouth" },
		extra = { decal = "RBXExtraDecal", part = "RBXExtraPart", motor = "ExtraMotor", zExtra = 0.036, label = "RBXExtra" },
	}
	local isHybrid = (data.mode == "HYBRID")
	local isPupilMode = (data.mode == "PUPIL_EYE")
	local hasDualSwitch = (not isPupilMode) and (type(data.dual_eyes_keyframes) == "table" and #data.dual_eyes_keyframes > 0)
	local isDualEyes = (not isPupilMode) and (
		(data.dual_eyes == true)
		or (type(data.left_eye_keyframes) == "table" and #data.left_eye_keyframes > 0)
		or (type(data.right_eye_keyframes) == "table" and #data.right_eye_keyframes > 0)
	)
	local hasPupilSwitch = (not isPupilMode) and (type(data.pupil_enabled_keyframes) == "table" and #data.pupil_enabled_keyframes > 0)
	local hasExtraSwitch = (type(data.extra_enabled_keyframes) == "table" and #data.extra_enabled_keyframes > 0)

	local faceHasMove = trackHasMove(data.face_transforms)
	local animateOrigOnFullFace = faceHasMove and (origTex ~= "")

	local function processEclipseChannel(chKey, kfList, tfList, hybridRole)
		local hasKfList = (type(kfList) == "table" and #kfList > 0)
		local hasMove = trackHasMove(tfList)
		if not hasKfList and not (chKey == "face" and animateOrigOnFullFace) then return end
		local info = CH_MAP[chKey]
		local targetObj = nil
		local targetProp = "Texture"
		if hasMove or not isPluginCleanDecalMode(head) then
			head:SetAttribute("FaceAnim_SetupMode", "MOTOR6D")
			local fp, _, dec = ensurePluginMotorDecalLayer(head, info.part, info.motor, info.zExtra)
			local sg = fp and fp:FindFirstChild("FaceLayerGui")
			local img = sg and sg:FindFirstChild("Img")
			if sg and img and img:IsA("ImageLabel") then
				sg.Enabled = true
				if dec then dec.Texture = ""; dec.Transparency = 1 end
				targetObj = img
				targetProp = "Image"
			else
				targetObj = dec
				targetProp = "Texture"
			end
			if hasMove then
				totalKeys += injectMotorPosesIntoEclipseKfs(info.part, tfList)
				patchEclipseKeyframeData(info.part, tfList)
			end
		else
			targetObj = ensurePluginCleanDecalLayer(head, info.decal, chKey == "face" and 2 or (chKey == "mouth" and 4 or 3))
		end
		if not targetObj then return end

		local propKeys = {}
		local isPupilCh = (chKey == "pupil" or chKey == "left_pupil" or chKey == "right_pupil")
		local isExtraCh = (chKey == "extra" or chKey:sub(1, 6) == "extra_")
		local useSwitchGate = (hybridRole and type(data.layer_switch_keyframes) == "table" and #data.layer_switch_keyframes > 0)
		local useDualGate = hasDualSwitch and (chKey == "eye" or chKey == "left_eye" or chKey == "right_eye")
		local usePupilGate = isPupilCh and (hasPupilSwitch or isHybrid)
		local useExtraGate = isExtraCh and hasExtraSwitch
		if useSwitchGate or useDualGate or usePupilGate or useExtraGate then
			local fSet = { [0] = true }
			if hasKfList then
				for _, kf in ipairs(kfList) do
					local f = math.max(0, math.floor((tonumber(kf.time_sec) or 0) * eclipseFps + 0.5))
					fSet[f] = true
				end
			end
			if useSwitchGate or (isPupilCh and isHybrid) then
				for _, skf in ipairs(data.layer_switch_keyframes or {}) do
					local f = math.max(0, math.floor((tonumber(skf.time_sec) or 0) * eclipseFps + 0.5))
					fSet[f] = true
				end
			end
			if useDualGate then
				for _, dkf in ipairs(data.dual_eyes_keyframes) do
					local f = math.max(0, math.floor((tonumber(dkf.time_sec) or 0) * eclipseFps + 0.5))
					fSet[f] = true
				end
			end
			if usePupilGate and hasPupilSwitch then
				for _, pkf in ipairs(data.pupil_enabled_keyframes) do
					local f = math.max(0, math.floor((tonumber(pkf.time_sec) or 0) * eclipseFps + 0.5))
					fSet[f] = true
				end
			end
			if useExtraGate then
				for _, xkf in ipairs(data.extra_enabled_keyframes) do
					local f = math.max(0, math.floor((tonumber(xkf.time_sec) or 0) * eclipseFps + 0.5))
					fSet[f] = true
				end
			end
			local sortedF = {}
			for f in pairs(fSet) do table.insert(sortedF, f) end
			table.sort(sortedF)
			local lastVal = nil
			for _, f in ipairs(sortedF) do
				local tSec = f / eclipseFps
				local allowed = true
				if useSwitchGate then
					local sw = sampleStep(data.layer_switch_keyframes, tSec)
					local useSplit = (sw ~= nil and (tonumber(sw.mode) or 0) >= 1)
					allowed = (hybridRole == "SPLIT" and useSplit) or (hybridRole == "FULL" and not useSplit)
				end
				if allowed and useDualGate then
					local dek = sampleStep(data.dual_eyes_keyframes, tSec)
					local isDualNow = (dek ~= nil and dek.enabled == true)
					if chKey == "eye" then
						allowed = not isDualNow
					else
						allowed = isDualNow
					end
				end
				if allowed and usePupilGate then
					local puNow = (data.pupil_enabled == true)
					local sw = isHybrid and sampleStep(data.layer_switch_keyframes, tSec) or nil
					if sw and (tonumber(sw.mode) or 0) == 2 then
						puNow = true
					elseif hasPupilSwitch then
						local pek = sampleStep(data.pupil_enabled_keyframes, tSec)
						puNow = (pek ~= nil and pek.enabled == true)
					end
					allowed = puNow
				end
				if allowed and useExtraGate then
					local xek = sampleStep(data.extra_enabled_keyframes, tSec)
					allowed = (xek ~= nil and xek.enabled == true)
				end
				local chAct = hasKfList and sampleStep(kfList, tSec) or nil
				local url = (allowed and chAct and chAct.roblox_texture_url) or ""
				if allowed and chKey == "face" and animateOrigOnFullFace and url == "" then
					url = origTex
				end
				if url ~= lastVal then
					table.insert(propKeys, { frame = f, val = url })
					activeFrames[f] = true
					lastVal = url
				end
			end
		else
			if hasKfList then
				for _, kf in ipairs(kfList) do
					local tSec = tonumber(kf.time_sec) or 0
					local f = math.max(0, math.floor(tSec * eclipseFps + 0.5))
					local url = kf.roblox_texture_url or ""
					if chKey == "face" and animateOrigOnFullFace and url == "" then
						url = origTex
					end
					table.insert(propKeys, { frame = f, val = url })
					activeFrames[f] = true
				end
			end
			table.sort(propKeys, function(a, b) return a.frame < b.frame end)
			local initUrl = (chKey == "face" and animateOrigOnFullFace) and origTex or ""
			if #propKeys == 0 or propKeys[1].frame > 0 then
				table.insert(propKeys, 1, { frame = 0, val = initUrl })
				activeFrames[0] = true
			end
		end
		if #propKeys > 0 then
			upsertEclipsePropRig(targetObj, info.label .. "_" .. targetProp, targetProp, "", propKeys, "Bezier")
			totalKeys += #propKeys
		end
	end

	-- Helper: combine Eye_Ctrl transform with Pupil transform for Eclipse Motor6D keyframes
	local function combineEyePupilTransforms(eyeTfs, pupilTfs)
		if type(eyeTfs) ~= "table" or #eyeTfs == 0 then return pupilTfs end
		if type(pupilTfs) ~= "table" or #pupilTfs == 0 then return eyeTfs end
		local tSet = {}
		for _, k in ipairs(eyeTfs) do tSet[tonumber(k.time_sec) or 0] = true end
		for _, k in ipairs(pupilTfs) do tSet[tonumber(k.time_sec) or 0] = true end
		local times = {}
		for ts in pairs(tSet) do table.insert(times, ts) end
		table.sort(times)
		local out = {}
		for _, ts in ipairs(times) do
			local ex, ey, esx, esy, erot = sampleTransform(eyeTfs, ts)
			local px, py, psx, psy, prot = sampleTransform(pupilTfs, ts)
			table.insert(out, {
				time_sec = ts,
				x = ex + px, y = ey + py,
				sx = esx * psx, sy = esy * psy,
				rot = erot + prot,
			})
		end
		return out
	end

	if isFull then
		processEclipseChannel("face", data.face_keyframes, data.face_transforms, nil)
	elseif isHybrid then
		processEclipseChannel("face", data.face_keyframes, data.face_transforms, "FULL")
		if hasDualSwitch then
			processEclipseChannel("eye", data.eye_keyframes, data.eye_transforms, "SPLIT")
			processEclipseChannel("left_eye", data.left_eye_keyframes, data.left_eye_transforms, "SPLIT")
			processEclipseChannel("right_eye", data.right_eye_keyframes, data.right_eye_transforms, "SPLIT")
		elseif isDualEyes then
			processEclipseChannel("left_eye", data.left_eye_keyframes, data.left_eye_transforms, "SPLIT")
			processEclipseChannel("right_eye", data.right_eye_keyframes, data.right_eye_transforms, "SPLIT")
		else
			processEclipseChannel("eye", data.eye_keyframes, data.eye_transforms, "SPLIT")
		end
		if data.pupil_enabled or hasPupilSwitch then
			processEclipseChannel("pupil", data.pupil_keyframes, combineEyePupilTransforms(data.eye_transforms, data.pupil_transforms), "SPLIT")
			processEclipseChannel("left_pupil", data.left_pupil_keyframes, combineEyePupilTransforms(data.eye_transforms, data.left_pupil_transforms), "SPLIT")
			processEclipseChannel("right_pupil", data.right_pupil_keyframes, combineEyePupilTransforms(data.eye_transforms, data.right_pupil_transforms), "SPLIT")
		end
		processEclipseChannel("mouth", data.mouth_keyframes, data.mouth_transforms, "SPLIT")
	else
		if hasDualSwitch then
			processEclipseChannel("eye", data.eye_keyframes, data.eye_transforms, nil)
			processEclipseChannel("left_eye", data.left_eye_keyframes, data.left_eye_transforms, nil)
			processEclipseChannel("right_eye", data.right_eye_keyframes, data.right_eye_transforms, nil)
		elseif isDualEyes then
			processEclipseChannel("left_eye", data.left_eye_keyframes, data.left_eye_transforms, nil)
			processEclipseChannel("right_eye", data.right_eye_keyframes, data.right_eye_transforms, nil)
		else
			processEclipseChannel("eye", data.eye_keyframes, data.eye_transforms, nil)
		end
		if isPupilMode or data.pupil_enabled or hasPupilSwitch then
			processEclipseChannel("pupil", data.pupil_keyframes, combineEyePupilTransforms(data.eye_transforms, data.pupil_transforms), nil)
			processEclipseChannel("left_pupil", data.left_pupil_keyframes, combineEyePupilTransforms(data.eye_transforms, data.left_pupil_transforms), nil)
			processEclipseChannel("right_pupil", data.right_pupil_keyframes, combineEyePupilTransforms(data.eye_transforms, data.right_pupil_transforms), nil)
		end
		processEclipseChannel("mouth", data.mouth_keyframes, data.mouth_transforms, nil)
	end
	if data.extra_enabled or hasExtraSwitch then
		if type(data.extra_layers) == "table" and #data.extra_layers > 0 then
			for _, exLyr in ipairs(data.extra_layers) do
				local idx = tonumber(exLyr.index) or 1
				local cKey = (idx == 1) and "extra" or ("extra_" .. idx)
				if not CH_MAP[cKey] then
					CH_MAP[cKey] = {
						decal = "RBXExtraDecal_" .. idx,
						part = "RBXExtraPart_" .. idx,
						motor = "ExtraMotor_" .. idx,
						zExtra = 0.036 + (idx - 1) * 0.0005,
						label = "RBXExtra" .. idx,
					}
				end
				processEclipseChannel(cKey, exLyr.keyframes, exLyr.transforms, nil)
			end
		else
			processEclipseChannel("extra", data.extra_keyframes, data.extra_transforms, nil)
		end
	end

	-- Hide original Head.face Decal via EclipseProperties Texture ("" when custom face/eye/mouth is active, origTex when original face is shown).
	-- Eclipse reliably steps Decal.Texture strings (unlike Decal.Transparency which Eclipse ignores on Decal rigs!).
	if origDecal and totalKeys > 0 then
		origDecal.Transparency = 0
		local sortedF = {}
		for f in pairs(activeFrames) do table.insert(sortedF, f) end
		table.sort(sortedF)
		if #sortedF == 0 or sortedF[1] > 0 then table.insert(sortedF, 1, 0) end
		local texKeys = {}
		local lastTex = nil
		for _, f in ipairs(sortedF) do
			local tSec = f / eclipseFps
			local anyOn = false
			local function isOn(track)
				local k = sampleStep(track, tSec)
				return (k ~= nil and k.roblox_texture_url ~= nil and k.roblox_texture_url ~= "")
			end
			if isFull then
				anyOn = animateOrigOnFullFace or isOn(data.face_keyframes)
			elseif isHybrid then
				local sw = sampleStep(data.layer_switch_keyframes, tSec)
				local useSplit = (sw ~= nil and (tonumber(sw.mode) or 0) >= 1)
				if useSplit then
					if hasDualSwitch then
						local dek = sampleStep(data.dual_eyes_keyframes, tSec)
						local isDualNow = (dek ~= nil and dek.enabled == true)
						if isDualNow then
							anyOn = isOn(data.left_eye_keyframes) or isOn(data.right_eye_keyframes) or isOn(data.mouth_keyframes)
						else
							anyOn = isOn(data.eye_keyframes) or isOn(data.mouth_keyframes)
						end
					else
						anyOn = isOn(data.eye_keyframes) or isOn(data.left_eye_keyframes) or isOn(data.right_eye_keyframes) or isOn(data.mouth_keyframes)
					end
				else
					anyOn = animateOrigOnFullFace or isOn(data.face_keyframes)
				end
			else
				if hasDualSwitch then
					local dek = sampleStep(data.dual_eyes_keyframes, tSec)
					local isDualNow = (dek ~= nil and dek.enabled == true)
					if isDualNow then
						anyOn = isOn(data.left_eye_keyframes) or isOn(data.right_eye_keyframes) or isOn(data.mouth_keyframes)
					else
						anyOn = isOn(data.eye_keyframes) or isOn(data.mouth_keyframes)
					end
				else
					anyOn = isOn(data.eye_keyframes) or isOn(data.left_eye_keyframes) or isOn(data.right_eye_keyframes) or isOn(data.mouth_keyframes)
				end
			end
			local texVal = anyOn and "" or origTex
			if texVal ~= lastTex then
				table.insert(texKeys, { frame = f, val = texVal })
				lastTex = texVal
			end
		end
		if #texKeys > 0 then
			upsertEclipsePropRig(origDecal, "OrigFace_Hide", "Texture", origTex, texKeys, "Bezier")
		end
	end

	-- Phase 3: Optional Body Animation Injection (from boundBodyKfs / RBXMonkey Bridge)
	local bodyNote = ""
	if C.includeBodyInInject and C.extractBodyPoseTracks then
		local srcBodyKfs = boundBodyKfs
		if (not srcBodyKfs or not srcBodyKfs.Parent) and rigModel then
			srcBodyKfs = resolveTargetBodyKfs(rigModel)
		end
		if srcBodyKfs and srcBodyKfs:IsA("KeyframeSequence") then
			local bTracks, bBones, bMaxT = C.extractBodyPoseTracks(srcBodyKfs)
			if bBones > 0 then
				local parentOf = {}
				for _, desc in ipairs(rigModel:GetDescendants()) do
					if desc:IsA("Motor6D") and desc.Part0 and desc.Part1 then
						parentOf[desc.Part1.Name] = desc.Part0.Name
					end
				end
				local existingKfs = anim:GetKeyframes()
				local function findOrCreateBodyKf(tSec)
					for _, kf in ipairs(existingKfs) do
						if math.abs(kf.Time - tSec) < 0.002 then return kf end
					end
					local nkf = Instance.new("Keyframe")
					nkf.Time = tSec
					nkf.Parent = anim
					table.insert(existingKfs, nkf)
					return nkf
				end
				local bodyKeyTotal = 0
				for boneName, kList in pairs(bTracks) do
					for _, k in ipairs(kList) do
						local kf = findOrCreateBodyKf(k.t)
						local function getOrCreatePose(bName)
							if bName == "HumanoidRootPart" or not parentOf[bName] then
								local p = kf:FindFirstChild(bName)
								if not p then
									p = Instance.new("Pose")
									p.Name = bName
									p.Weight = 0
									p.CFrame = CFrame.new()
									p.Parent = kf
								end
								return p
							else
								local par = getOrCreatePose(parentOf[bName])
								local p = par:FindFirstChild(bName)
								if not p then
									p = Instance.new("Pose")
									p.Name = bName
									p.Weight = 0
									p.CFrame = CFrame.new()
									p.Parent = par
								end
								return p
							end
						end
						local bp = getOrCreatePose(boneName)
						bp.Weight = 1
						bp.CFrame = k.cf
						if k.style then bp.EasingStyle = k.style end
						if k.dir then bp.EasingDirection = k.dir end
						bp:SetAttribute("EclipseAuthored", true)
						bodyKeyTotal += 1
					end
				end
				local endFrame = math.ceil(bMaxT * eclipseFps)
				if endFrame > (tonumber(anim:GetAttribute("EclipseTimelineEnd")) or 0) then
					anim:SetAttribute("EclipseTimelineEnd", endFrame)
				end

				-- CRITICAL: Also patch EclipseKeyframeData (if present) so Eclipse loads body curves from its JSON cache!
				local ekd = anim:FindFirstChild("EclipseKeyframeData")
				if ekd then
					local chunks = {}
					for _, ch in ipairs(ekd:GetChildren()) do
						if ch:IsA("StringValue") then table.insert(chunks, ch) end
					end
					table.sort(chunks, function(a, b) return a.Name < b.Name end)
					if #chunks > 0 then
						local joinedParts = {}
						for _, ch in ipairs(chunks) do
							local okC, cVal = pcall(function() return HttpService:JSONDecode(ch.Value) end)
							if okC and typeof(cVal) == "buffer" then
								table.insert(joinedParts, buffer.tostring(cVal))
							else
								table.insert(joinedParts, ch.Value)
							end
						end
						local okDec, decoded = pcall(function() return HttpService:JSONDecode(table.concat(joinedParts)) end)
						if okDec and typeof(decoded) == "buffer" then
							local ok2, d2 = pcall(function() return HttpService:JSONDecode(buffer.tostring(decoded)) end)
							if ok2 and type(d2) == "table" then decoded = d2 else decoded = nil end
						end
						if okDec and type(decoded) == "table" and type(decoded.tracks) == "table" then
							local function cfToQuat(cf)
								local _, _, _, m00, m01, m02, m10, m11, m12, m20, m21, m22 = cf:GetComponents()
								local tr = m00 + m11 + m22
								local qw, qx, qy, qz
								if tr > 0 then
									local s = math.sqrt(tr + 1.0) * 2
									qw = 0.25 * s
									qx = (m21 - m12) / s
									qy = (m02 - m20) / s
									qz = (m10 - m01) / s
								elseif m00 > m11 and m00 > m22 then
									local s = math.sqrt(1.0 + m00 - m11 - m22) * 2
									qw = (m21 - m12) / s
									qx = 0.25 * s
									qy = (m01 + m10) / s
									qz = (m02 + m20) / s
								elseif m11 > m22 then
									local s = math.sqrt(1.0 + m11 - m00 - m22) * 2
									qw = (m02 - m20) / s
									qx = (m01 + m10) / s
									qy = 0.25 * s
									qz = (m12 + m21) / s
								else
									local s = math.sqrt(1.0 + m22 - m00 - m11) * 2
									qw = (m10 - m01) / s
									qx = (m02 + m20) / s
									qy = (m12 + m21) / s
									qz = 0.25 * s
								end
								return qw, qx, qy, qz
							end
							local function unwrapDegB(val, prev)
								if prev == nil then return val end
								while val - prev > 180 do val -= 360 end
								while val - prev < -180 do val += 360 end
								return val
							end

							local baseC0ByBone = {}
							for _, desc in ipairs(rigModel:GetDescendants()) do
								if desc:IsA("Motor6D") and desc.Part1 then
									local savedBase = desc:GetAttribute("FaceAnim_BaseC0")
									baseC0ByBone[desc.Part1.Name] = (typeof(savedBase) == "CFrame") and savedBase or desc.C0
								end
							end

							local anyPatched = false
							for boneName, kList in pairs(bTracks) do
								local baseC0 = baseC0ByBone[boneName] or CFrame.new()
								local byFrame = {}
								local frameList = {}
								for _, k in ipairs(kList) do
									local f = math.max(0, math.floor(k.t * eclipseFps + 0.5))
									if not byFrame[f] then table.insert(frameList, f) end
									byFrame[f] = k.cf
								end
								table.sort(frameList)

								local newKeys = {}
								local prevRx, prevRy, prevRz = nil, nil, nil
								local prevQW, prevQX, prevQY, prevQZ = nil, nil, nil, nil
								for _, frameNum in ipairs(frameList) do
									-- CRITICAL: EclipseKeyframeData stores full Motor6D.C0 (= baseC0 * Pose.CFrame), NOT raw Transform!
									local cf = baseC0 * byFrame[frameNum]
									local c0Arr = { cf:GetComponents() }
									local qW, qX, qY, qZ = cfToQuat(cf)
									if prevQW ~= nil and (qW * prevQW + qX * prevQX + qY * prevQY + qZ * prevQZ) < 0 then
										qW, qX, qY, qZ = -qW, -qX, -qY, -qZ
									end
									prevQW, prevQX, prevQY, prevQZ = qW, qX, qY, qZ
									local eRx, eRy, eRz = cf:ToEulerAngles(Enum.RotationOrder.ZYX)
									local rotXDeg = unwrapDegB(math.deg(eRx), prevRx); prevRx = rotXDeg
									local rotYDeg = unwrapDegB(math.deg(eRy), prevRy); prevRy = rotYDeg
									local rotZDeg = unwrapDegB(math.deg(eRz), prevRz); prevRz = rotZDeg

									table.insert(newKeys, {
										frame = frameNum,
										data = {
											T = {
												"Amplitude", 1,
												"Authored", true,
												"BezierPoints", { T = { 1, 0.42, 2, 0, 3, 0.58, 4, 1 } },
												"C0", { C = c0Arr },
												"Channels", {
													T = {
														"loc_x", { T = { "Value", cf.X } },
														"loc_y", { T = { "Value", cf.Y } },
														"loc_z", { T = { "Value", cf.Z } },
														"qrot_w", { T = { "Value", qW } },
														"qrot_x", { T = { "Value", qX } },
														"qrot_y", { T = { "Value", qY } },
														"qrot_z", { T = { "Value", qZ } },
														"scale_x", { T = { "Value", 1 } },
														"scale_y", { T = { "Value", 1 } },
														"scale_z", { T = { "Value", 1 } },
													},
												},
												"EasingDirection", "Automatic",
												"EasingStyle", "Bezier",
												"Frame", frameNum,
												"GraphCurves", {
													T = {
														"rot_x", { T = { "HandleType", "AutoClamped", "Interpolation", "Bezier", "RotationOrder", "XYZ", "Value", rotXDeg } },
														"rot_y", { T = { "HandleType", "AutoClamped", "Interpolation", "Bezier", "RotationOrder", "XYZ", "Value", rotYDeg } },
														"rot_z", { T = { "HandleType", "AutoClamped", "Interpolation", "Bezier", "RotationOrder", "XYZ", "Value", rotZDeg } },
													},
												},
												"HandleType", "AutoClamped",
												"Overshoot", 1.70158,
												"Parented", true,
												"Period", 0.3,
												"QuaternionInterpolationVersion", 2,
												"Time", frameNum / eclipseFps,
												"WholePoseScale", { T = { "scale_x", 1, "scale_y", 1, "scale_z", 1 } },
											},
										},
									})
								end

								local foundTr = false
								for _, tr in ipairs(decoded.tracks) do
									if type(tr.path) == "table" and tr.path[1] and tr.path[1].name == boneName then
										tr.keys = newKeys
										foundTr = true
										break
									end
								end
								if not foundTr then
									table.insert(decoded.tracks, {
										path = { { name = boneName } },
										keys = newKeys,
									})
								end
								anyPatched = true
							end

							if anyPatched then
								local outJson = HttpService:JSONEncode(decoded)
								for _, ch in ipairs(ekd:GetChildren()) do ch:Destroy() end
								local chunkSize = 160000
								local cIdx = 0
								local pos = 1
								while pos <= #outJson do
									cIdx += 1
									local sv = Instance.new("StringValue")
									sv.Name = string.format("%06d", cIdx)
									sv.Value = string.sub(outJson, pos, pos + chunkSize - 1)
									sv.Parent = ekd
									pos += chunkSize
								end
								ekd:SetAttribute("ChunkCount", cIdx)
								ekd:SetAttribute("Encoding", "json-chunks-v1")
								ekd:SetAttribute("Bytes", #outJson)
							end
						end
					end
				end

				totalKeys += bodyKeyTotal
				bodyNote = string.format(" + Body(%d bones, %d KFs)", bBones, bodyKeyTotal)
			end
		end
	end

	local rigKind = (rigModel and rigModel:FindFirstChild("UpperTorso")) and "R15" or "R6"
	local spTag = fromSavedPack and (" [Saved Pack: " .. fromSavedPack .. "]") or ""
	print(string.format("[KanirFace -> Eclipse] OK: %s / %s (%s) | keys=%d | srcFps=%s%s%s", saveFolder.Name, rigFolder.Name, rigKind, totalKeys, tostring(data.fps or "?"), bodyNote, spTag))
	Selection:Set({saveFolder})
	setStatus((fromSavedPack and ("[Saved Pack: " .. fromSavedPack .. "] ") or "") .. string.format(L("ok_eclipse_inject"), saveFolder.Name, rigFolder.Name, totalKeys) .. bodyNote, C.green)
	end)
	end
	refreshEclipseSaves(getSelectedEclipseSave())
	local _sv = getSelectedEclipseSave()
	if not _sv or not C.fpsGuard then _doInject(); return end
	C.fpsGuard.checkAndRun("Eclipse", _sv.Name, C.peekSaveFps("Eclipse", _sv), _doInject)
end)

-- ============================================================================
-- APEX ANIMATOR INTEGRATION (zstd + Base64 JSON in Rig.__ApexAnimatorSaves)
-- ============================================================================
do
local EncodingService = game:GetService("EncodingService")

local function decodeApexSavePayload(rawAttr)
	if type(rawAttr) ~= "string" or rawAttr == "" then
		return nil, "Empty Apex_Save attribute"
	end
	local jsonStr = rawAttr
	if string.sub(rawAttr, 1, 5) == "zstd:" then
		local b64 = string.sub(rawAttr, 6)
		local okDec, decStr = pcall(function()
			local compBuf = EncodingService:Base64Decode(buffer.fromstring(b64))
			local rawBuf = EncodingService:DecompressBuffer(compBuf, Enum.CompressionAlgorithm.Zstd)
			return buffer.tostring(rawBuf)
		end)
		if not okDec then
			return nil, tostring(decStr)
		end
		jsonStr = decStr
	end
	local okJson, parsed = pcall(function()
		return HttpService:JSONDecode(jsonStr)
	end)
	if not okJson or type(parsed) ~= "table" then
		return nil, tostring(parsed)
	end
	return parsed, nil
end
C.decodeApexSavePayload = decodeApexSavePayload

local function encodeApexSavePayload(payload)
	local jsonStr = HttpService:JSONEncode(payload)
	local compBuf = EncodingService:CompressBuffer(buffer.fromstring(jsonStr), Enum.CompressionAlgorithm.Zstd)
	local b64Buf = EncodingService:Base64Encode(compBuf)
	return "zstd:" .. buffer.tostring(b64Buf)
end

local function buildApexRelPath(rigModel, inst)
	local parts = {}
	local cur = inst
	while cur and cur ~= rigModel do
		table.insert(parts, 1, cur.Name)
		cur = cur.Parent
	end
	return table.concat(parts, "/")
end

apexUI.refreshBtn.MouseButton1Click:Connect(function()
	apexUI.refreshSaves(apexUI.getSelectedSave())
end)

apexUI.nextBtn.MouseButton1Click:Connect(function()
	if #apexUI.savesList == 0 then
		apexUI.refreshSaves()
	end
	if #apexUI.savesList > 0 then
		apexUI.saveIndex = (apexUI.saveIndex % #apexUI.savesList) + 1
		apexUI.refreshSaves(apexUI.savesList[apexUI.saveIndex])
	end
end)

apexUI.injectBtn.MouseButton1Click:Connect(function()
	local function _doInject()
	C.runSafe("Apex", function()
	local fromSavedPack = C.activeSavedPackName
	stopPreview(true)
	apexUI.refreshSaves(apexUI.getSelectedSave())
	local saveCfg = apexUI.getSelectedSave()
	if not saveCfg then
		setStatus(L("err_apex_none"), C.amber)
		return
	end

	local data = loadFaceData()
	if not data then
		setStatus(L("err_json"), C.red)
		return
	end

	local savesFolder = saveCfg.Parent
	local rigModel = savesFolder and savesFolder.Parent or nil
	local head = rigModel and rigModel:FindFirstChild("Head") or nil
	if not head then
		local selHead, selRig = findHeadFromSelection()
		head, rigModel = selHead, selRig
	end
	if not head or not rigModel then
		setStatus(L("err_no_head"), C.red)
		return
	end

	if ensurePluginExtraLayersFromData then
		ensurePluginExtraLayersFromData(head, data)
	end

	local payload, decErr = decodeApexSavePayload(saveCfg:GetAttribute("Apex_Save"))
	if not payload then
		setStatus(string.format(L("err_apex_decode"), tostring(decErr)), C.red)
		return
	end

	local apexFps = tonumber(payload.fps) or 60
	local lim = (data.limit_enabled == true)
	local isFull = (data.mode == "FULL")
	local isHybrid = (data.mode == "HYBRID")
	local isPupilMode = (data.mode == "PUPIL_EYE")
	local hasDualSwitch = (not isPupilMode) and (type(data.dual_eyes_keyframes) == "table" and #data.dual_eyes_keyframes > 0)
	local isDualEyes = (not isPupilMode) and (
		(data.dual_eyes == true)
		or (type(data.left_eye_keyframes) == "table" and #data.left_eye_keyframes > 0)
		or (type(data.right_eye_keyframes) == "table" and #data.right_eye_keyframes > 0)
	)
	local hasPupilSwitch = (not isPupilMode) and (type(data.pupil_enabled_keyframes) == "table" and #data.pupil_enabled_keyframes > 0)
	local hasExtraSwitch = (type(data.extra_enabled_keyframes) == "table" and #data.extra_enabled_keyframes > 0)

	local function trackHasMove(tfList)
		if type(tfList) ~= "table" then return false end
		for _, k in ipairs(tfList) do
			if isPluginTransformMoved(k.x, k.y, k.sx, k.sy, k.rot) then return true end
		end
		return false
	end

	local origDecal = findOriginalFaceDecal(head)
	local origTex = ""
	if origDecal then
		origTex = head:GetAttribute("FaceAnim_OrigTex") or ""
		if origTex == "" and origDecal.Texture ~= "" then
			origTex = origDecal.Texture
			head:SetAttribute("FaceAnim_OrigTex", origTex)
		end
	end

	local mesh = head:FindFirstChildOfClass("SpecialMesh")
	local xScale = (mesh and mesh.Scale.X) or 1.0
	local yScale = (mesh and mesh.Scale.Y) or 1.0
	local headH = head.Size.Y * yScale
	local baseW = (mesh and (head.Size.Z * xScale) or head.Size.X) * 0.81
	local baseH = headH * 0.81

	payload.joints = type(payload.joints) == "table" and payload.joints or {}
	payload.props = type(payload.props) == "table" and payload.props or {}

	local maxTimeSec = tonumber(payload.length) or 0
	local function noteTime(tSec)
		if tSec > maxTimeSec then maxTimeSec = tSec end
	end

	local function buildDenseApexTransformList(tfList)
		if type(tfList) ~= "table" or #tfList == 0 then return {} end
		local sorted = {}
		for _, k in ipairs(tfList) do table.insert(sorted, k) end
		table.sort(sorted, function(a, b) return (tonumber(a.time_sec) or 0) < (tonumber(b.time_sec) or 0) end)

		local out = {}
		local lastFrame = -1
		local function pushSample(frameNum, tSec, nx, ny, rot, sx, sy)
			if frameNum == lastFrame and #out > 0 then
				out[#out] = { frameNum = frameNum, time_sec = tSec, x = nx, y = ny, rot = rot, sx = sx, sy = sy }
				return
			end
			lastFrame = frameNum
			table.insert(out, { frameNum = frameNum, time_sec = tSec, x = nx, y = ny, rot = rot, sx = sx, sy = sy })
		end

		for i = 1, #sorted do
			local a = sorted[i]
			local tA = tonumber(a.time_sec) or 0
			local fA = math.max(0, math.floor(tA * apexFps + 0.5))
			local nxA = tonumber(a.x) or 0
			local nyA = tonumber(a.y) or 0
			local rotA = tonumber(a.rot) or 0
			local sxA = tonumber(a.sx) or 1
			local syA = tonumber(a.sy) or 1
			if lim then
				nxA = clamp(nxA, -LIMIT_X, LIMIT_X)
				nyA = clamp(nyA, -LIMIT_Y, LIMIT_Y)
			end
			pushSample(fA, fA / apexFps, nxA, nyA, rotA, sxA, syA)

			if i < #sorted then
				local b = sorted[i + 1]
				local tB = tonumber(b.time_sec) or 0
				local fB = math.max(0, math.floor(tB * apexFps + 0.5))
				local nxB = tonumber(b.x) or 0
				local nyB = tonumber(b.y) or 0
				local rotB = tonumber(b.rot) or 0
				local sxB = tonumber(b.sx) or 1
				local syB = tonumber(b.sy) or 1
				if lim then
					nxB = clamp(nxB, -LIMIT_X, LIMIT_X)
					nyB = clamp(nyB, -LIMIT_Y, LIMIT_Y)
				end
				local yawA, yawB = nxA * 1.48, nxB * 1.48
				local hasCombined = (math.abs(yawA) > 0.02 or math.abs(yawB) > 0.02)
					and (math.abs(rotA) > 0.02 or math.abs(rotB) > 0.02)
				local angSpan = math.abs(yawB - yawA) + math.abs(rotB - rotA)
				if hasCombined and angSpan > 0.14 and (fB - fA) > 1 then
					local steps = math.min(fB - fA, math.max(2, math.ceil(angSpan / 0.14)))
					for s = 1, steps - 1 do
						local fMid = math.floor(fA + (fB - fA) * (s / steps) + 0.5)
						if fMid > lastFrame and fMid < fB then
							local u = (fMid - fA) / (fB - fA)
							pushSample(
								fMid,
								fMid / apexFps,
								nxA + (nxB - nxA) * u,
								nyA + (nyB - nyA) * u,
								rotA + (rotB - rotA) * u,
								sxA + (sxB - sxA) * u,
								syA + (syB - syA) * u
							)
						end
					end
				end
			end
		end
		return out
	end

	-- Lossless linear sample simplification for Apex curves (removes flat runs & collinear mid-points)
	local function simplifyApexSamples(samples, eps)
		local n = #samples
		if n <= 2 then return samples end
		eps = eps or 1e-4
		local firstV = samples[1].v
		local allSame = true
		for i = 2, n do
			if math.abs(samples[i].v - firstV) > eps then
				allSame = false
				break
			end
		end
		if allSame then
			return { samples[1] }
		end
		local out = { samples[1] }
		local anchor = 1
		local i = 2
		while i < n do
			local a = samples[anchor]
			local c = samples[i + 1]
			local dt = c.t - a.t
			local okCol = true
			if dt > 1e-6 then
				for j = anchor + 1, i do
					local b = samples[j]
					local alpha = (b.t - a.t) / dt
					local interp = a.v + (c.v - a.v) * alpha
					if math.abs(b.v - interp) > eps then
						okCol = false
						break
					end
				end
			end
			if okCol then
				i += 1
			else
				table.insert(out, samples[i])
				anchor = i
				i += 1
			end
		end
		table.insert(out, samples[n])
		return out
	end

	local function buildApexCurveKeys(samples, eps)
		local simp = simplifyApexSamples(samples, eps)
		local keys = {}
		local n = #simp
		for i = 1, n do
			local cur = simp[i]
			local prevT = (i > 1) and simp[i - 1].t or nil
			local nextT = (i < n) and simp[i + 1].t or nil
			local dtL = prevT and math.max(1 / (apexFps * 3), (cur.t - prevT) / 3) or (1 / 6)
			local dtR = nextT and math.max(1 / (apexFps * 3), (nextT - cur.t) / 3) or (1 / 6)
			table.insert(keys, {
				t = cur.t,
				v = cur.v,
				handleL = { -dtL, 0 },
				handleR = { dtR, 0 },
			})
		end
		return keys
	end

	local function injectApexJointAndScale(partName, tfList)
		local dense = buildDenseApexTransformList(tfList)
		if #dense == 0 then return 0 end

		local pxS, pyS, pzS, rxS, ryS, rzS = {}, {}, {}, {}, {}, {}
		local sizeKeys = {}
		local hasScale = false
		local prevRx, prevRy, prevRz = nil, nil, nil
		local function unwrapRad(val, prev)
			if prev == nil then return val end
			while val - prev > math.pi do val -= math.pi * 2 end
			while val - prev < -math.pi do val += math.pi * 2 end
			return val
		end

		for _, k in ipairs(dense) do
			local tSec = k.time_sec
			noteTime(tSec)
			local yaw = k.x * 1.48
			local yPos = k.y * headH * 0.85
			local roll = k.rot
			local cf = CFrame.Angles(0, yaw, 0) * CFrame.new(0, yPos, 0) * CFrame.Angles(0, 0, roll)
			local rx, ry, rz
			if math.abs(roll) < 1e-4 then
				-- Pure yaw orbit (supports full 360° wrap past ±90° with ZERO Euler gimbal flip!)
				rx, ry, rz = 0, yaw, 0
			else
				local rx1, ry1, rz1 = cf:ToEulerAnglesXYZ()
				if prevRx ~= nil then
					-- Pick the continuous XYZ Euler branch (direct vs π-flipped) to prevent ±90° gimbal pops
					local a1, b1, c1 = unwrapRad(rx1, prevRx), unwrapRad(ry1, prevRy), unwrapRad(rz1, prevRz)
					local a2, b2, c2 = unwrapRad(rx1 + math.pi, prevRx), unwrapRad(math.pi - ry1, prevRy), unwrapRad(rz1 + math.pi, prevRz)
					local d1 = math.abs(a1 - prevRx) + math.abs(b1 - prevRy) + math.abs(c1 - prevRz)
					local d2 = math.abs(a2 - prevRx) + math.abs(b2 - prevRy) + math.abs(c2 - prevRz)
					if d2 < d1 then
						rx, ry, rz = a2, b2, c2
					else
						rx, ry, rz = a1, b1, c1
					end
				else
					rx, ry, rz = rx1, ry1, rz1
				end
			end
			rx = unwrapRad(rx, prevRx)
			ry = unwrapRad(ry, prevRy)
			rz = unwrapRad(rz, prevRz)
			prevRx, prevRy, prevRz = rx, ry, rz

			table.insert(pxS, { t = tSec, v = cf.X })
			table.insert(pyS, { t = tSec, v = cf.Y })
			table.insert(pzS, { t = tSec, v = cf.Z })
			table.insert(rxS, { t = tSec, v = rx })
			table.insert(ryS, { t = tSec, v = ry })
			table.insert(rzS, { t = tSec, v = rz })

			if math.abs(k.sx - 1) > 0.005 or math.abs(k.sy - 1) > 0.005 then
				hasScale = true
			end
			table.insert(sizeKeys, { t = tSec, v = { baseW * k.sx, baseH * k.sy, 0.001 } })
		end

		payload.joints[partName] = {
			rotationMode = "XYZ",
			channels = {
				px = { keys = buildApexCurveKeys(pxS, 1e-4) },
				py = { keys = buildApexCurveKeys(pyS, 1e-4) },
				pz = { keys = buildApexCurveKeys(pzS, 1e-4) },
				rx = { keys = buildApexCurveKeys(rxS, 1e-3) },
				ry = { keys = buildApexCurveKeys(ryS, 1e-3) },
				rz = { keys = buildApexCurveKeys(rzS, 1e-3) },
			},
		}

		if hasScale then
			-- Deduplicate consecutive identical Size holds losslessly
			local optSizeKeys = {}
			local nSz = #sizeKeys
			local function sameSz(a, b)
				return math.abs(a.v[1] - b.v[1]) < 1e-4 and math.abs(a.v[2] - b.v[2]) < 1e-4 and math.abs(a.v[3] - b.v[3]) < 1e-4
			end
			for i = 1, nSz do
				if i == 1 or i == nSz or not (sameSz(sizeKeys[i - 1], sizeKeys[i]) and sameSz(sizeKeys[i], sizeKeys[i + 1])) then
					table.insert(optSizeKeys, sizeKeys[i])
				end
			end
			local pEntry = payload.props[partName]
			if type(pEntry) ~= "table" then
				pEntry = { className = "BasePart", properties = {} }
				payload.props[partName] = pEntry
			end
			pEntry.className = pEntry.className or "BasePart"
			pEntry.properties = type(pEntry.properties) == "table" and pEntry.properties or {}
			pEntry.properties.Size = {
				type = "Vector3",
				keys = optSizeKeys,
			}
		end

		return #dense
	end

	local function upsertApexStringProp(targetInst, propName, keyEntries)
		if not targetInst or #keyEntries == 0 then return end
		local relPath = buildApexRelPath(rigModel, targetInst)
		if relPath == "" then return end
		local pEntry = payload.props[relPath]
		if type(pEntry) ~= "table" then
			pEntry = { className = targetInst.ClassName, properties = {} }
			payload.props[relPath] = pEntry
		end
		pEntry.className = targetInst.ClassName
		pEntry.properties = type(pEntry.properties) == "table" and pEntry.properties or {}
		local keysOut = {}
		for _, k in ipairs(keyEntries) do
			local tSec = k.frame / apexFps
			noteTime(tSec)
			table.insert(keysOut, { t = tSec, v = tostring(k.val or "") })
		end
		pEntry.properties[propName] = {
			type = "string",
			keys = keysOut,
		}
	end

	local totalKeys = 0
	local activeFrames = {}
	local CH_MAP = {
		face = { decal = "RBXFullFaceDecal", part = "RBXFullFacePart", motor = "FullFaceMotor", zExtra = 0.015 },
		eye = { decal = "RBXEyeDecal", part = "RBXEyePart", motor = "EyeMotor", zExtra = 0.018 },
		left_eye = { decal = "RBXLeftEyeDecal", part = "RBXLeftEyePart", motor = "LeftEyeMotor", zExtra = 0.019 },
		right_eye = { decal = "RBXRightEyeDecal", part = "RBXRightEyePart", motor = "RightEyeMotor", zExtra = 0.020 },
		pupil = { decal = "RBXPupilDecal", part = "RBXPupilPart", motor = "PupilMotor", zExtra = 0.032 },
		left_pupil = { decal = "RBXLeftPupilDecal", part = "RBXLeftPupilPart", motor = "LeftPupilMotor", zExtra = 0.0324 },
		right_pupil = { decal = "RBXRightPupilDecal", part = "RBXRightPupilPart", motor = "RightPupilMotor", zExtra = 0.0328 },
		mouth = { decal = "RBXMouthDecal", part = "RBXMouthPart", motor = "MouthMotor", zExtra = 0.022 },
		extra = { decal = "RBXExtraDecal", part = "RBXExtraPart", motor = "ExtraMotor", zExtra = 0.036 },
	}

	local faceHasMove = trackHasMove(data.face_transforms)
	local animateOrigOnFullFace = faceHasMove and (origTex ~= "")

	local function processApexChannel(chKey, kfList, tfList, hybridRole)
		local hasKfList = (type(kfList) == "table" and #kfList > 0)
		local hasMove = trackHasMove(tfList)
		if not hasKfList and not (chKey == "face" and animateOrigOnFullFace) then return end
		local info = CH_MAP[chKey]
		local targetObj = nil
		local targetProp = "Texture"
		if hasMove or not isPluginCleanDecalMode(head) then
			head:SetAttribute("FaceAnim_SetupMode", "MOTOR6D")
			local fp, _, dec = ensurePluginMotorDecalLayer(head, info.part, info.motor, info.zExtra)
			local sg = fp and fp:FindFirstChild("FaceLayerGui")
			local img = sg and sg:FindFirstChild("Img")
			if sg and img and img:IsA("ImageLabel") then
				sg.Enabled = true
				if dec then dec.Texture = ""; dec.Transparency = 1 end
				targetObj = img
				targetProp = "Image"
			else
				targetObj = dec
				targetProp = "Texture"
			end
			if hasMove then
				totalKeys += injectApexJointAndScale(info.part, tfList)
			end
		else
			targetObj = ensurePluginCleanDecalLayer(head, info.decal, chKey == "face" and 2 or (chKey == "mouth" and 4 or 3))
		end
		if not targetObj then return end

		local propKeys = {}
		local isPupilCh = (chKey == "pupil" or chKey == "left_pupil" or chKey == "right_pupil")
		local isExtraCh = (chKey == "extra" or chKey:sub(1, 6) == "extra_")
		local useSwitchGate = (hybridRole and type(data.layer_switch_keyframes) == "table" and #data.layer_switch_keyframes > 0)
		local useDualGate = hasDualSwitch and (chKey == "eye" or chKey == "left_eye" or chKey == "right_eye")
		local usePupilGate = isPupilCh and (hasPupilSwitch or isHybrid)
		local useExtraGate = isExtraCh and hasExtraSwitch
		if useSwitchGate or useDualGate or usePupilGate or useExtraGate then
			local fSet = { [0] = true }
			if hasKfList then
				for _, kf in ipairs(kfList) do
					local f = math.max(0, math.floor((tonumber(kf.time_sec) or 0) * apexFps + 0.5))
					fSet[f] = true
				end
			end
			if useSwitchGate or (isPupilCh and isHybrid) then
				for _, skf in ipairs(data.layer_switch_keyframes or {}) do
					local f = math.max(0, math.floor((tonumber(skf.time_sec) or 0) * apexFps + 0.5))
					fSet[f] = true
				end
			end
			if useDualGate then
				for _, dkf in ipairs(data.dual_eyes_keyframes) do
					local f = math.max(0, math.floor((tonumber(dkf.time_sec) or 0) * apexFps + 0.5))
					fSet[f] = true
				end
			end
			if usePupilGate and hasPupilSwitch then
				for _, pkf in ipairs(data.pupil_enabled_keyframes) do
					local f = math.max(0, math.floor((tonumber(pkf.time_sec) or 0) * apexFps + 0.5))
					fSet[f] = true
				end
			end
			if useExtraGate then
				for _, xkf in ipairs(data.extra_enabled_keyframes) do
					local f = math.max(0, math.floor((tonumber(xkf.time_sec) or 0) * apexFps + 0.5))
					fSet[f] = true
				end
			end
			local sortedF = {}
			for f in pairs(fSet) do table.insert(sortedF, f) end
			table.sort(sortedF)
			local lastVal = nil
			for _, f in ipairs(sortedF) do
				local tSec = f / apexFps
				local allowed = true
				if useSwitchGate then
					local sw = sampleStep(data.layer_switch_keyframes, tSec)
					local useSplit = (sw ~= nil and (tonumber(sw.mode) or 0) >= 1)
					allowed = (hybridRole == "SPLIT" and useSplit) or (hybridRole == "FULL" and not useSplit)
				end
				if allowed and useDualGate then
					local dek = sampleStep(data.dual_eyes_keyframes, tSec)
					local isDualNow = (dek ~= nil and dek.enabled == true)
					allowed = (chKey == "eye") and (not isDualNow) or isDualNow
				end
				if allowed and usePupilGate then
					local puNow = (data.pupil_enabled == true)
					local sw = isHybrid and sampleStep(data.layer_switch_keyframes, tSec) or nil
					if sw and (tonumber(sw.mode) or 0) == 2 then
						puNow = true
					elseif hasPupilSwitch then
						local pek = sampleStep(data.pupil_enabled_keyframes, tSec)
						puNow = (pek ~= nil and pek.enabled == true)
					end
					allowed = puNow
				end
				if allowed and useExtraGate then
					local xek = sampleStep(data.extra_enabled_keyframes, tSec)
					allowed = (xek ~= nil and xek.enabled == true)
				end
				local chAct = hasKfList and sampleStep(kfList, tSec) or nil
				local url = (allowed and chAct and chAct.roblox_texture_url) or ""
				if allowed and chKey == "face" and animateOrigOnFullFace and url == "" then
					url = origTex
				end
				if url ~= lastVal then
					table.insert(propKeys, { frame = f, val = url })
					activeFrames[f] = true
					lastVal = url
				end
			end
		else
			if hasKfList then
				for _, kf in ipairs(kfList) do
					local tSec = tonumber(kf.time_sec) or 0
					local f = math.max(0, math.floor(tSec * apexFps + 0.5))
					local url = kf.roblox_texture_url or ""
					if chKey == "face" and animateOrigOnFullFace and url == "" then
						url = origTex
					end
					table.insert(propKeys, { frame = f, val = url })
					activeFrames[f] = true
				end
			end
			table.sort(propKeys, function(a, b) return a.frame < b.frame end)
			local initUrl = (chKey == "face" and animateOrigOnFullFace) and origTex or ""
			if #propKeys == 0 or propKeys[1].frame > 0 then
				table.insert(propKeys, 1, { frame = 0, val = initUrl })
				activeFrames[0] = true
			end
		end
		if #propKeys > 0 then
			upsertApexStringProp(targetObj, targetProp, propKeys)
			totalKeys += #propKeys
		end
	end

	local function combineEyePupilTransforms(eyeTfs, pupilTfs)
		if type(eyeTfs) ~= "table" or #eyeTfs == 0 then return pupilTfs end
		if type(pupilTfs) ~= "table" or #pupilTfs == 0 then return eyeTfs end
		local tSet = {}
		for _, k in ipairs(eyeTfs) do tSet[tonumber(k.time_sec) or 0] = true end
		for _, k in ipairs(pupilTfs) do tSet[tonumber(k.time_sec) or 0] = true end
		local times = {}
		for ts in pairs(tSet) do table.insert(times, ts) end
		table.sort(times)
		local out = {}
		for _, ts in ipairs(times) do
			local ex, ey, esx, esy, erot = sampleTransform(eyeTfs, ts)
			local px, py, psx, psy, prot = sampleTransform(pupilTfs, ts)
			table.insert(out, {
				time_sec = ts,
				x = ex + px, y = ey + py,
				sx = esx * psx, sy = esy * psy,
				rot = erot + prot,
			})
		end
		return out
	end

	if isFull then
		processApexChannel("face", data.face_keyframes, data.face_transforms, nil)
	elseif isHybrid then
		processApexChannel("face", data.face_keyframes, data.face_transforms, "FULL")
		if hasDualSwitch then
			processApexChannel("eye", data.eye_keyframes, data.eye_transforms, "SPLIT")
			processApexChannel("left_eye", data.left_eye_keyframes, data.left_eye_transforms, "SPLIT")
			processApexChannel("right_eye", data.right_eye_keyframes, data.right_eye_transforms, "SPLIT")
		elseif isDualEyes then
			processApexChannel("left_eye", data.left_eye_keyframes, data.left_eye_transforms, "SPLIT")
			processApexChannel("right_eye", data.right_eye_keyframes, data.right_eye_transforms, "SPLIT")
		else
			processApexChannel("eye", data.eye_keyframes, data.eye_transforms, "SPLIT")
		end
		if data.pupil_enabled or hasPupilSwitch then
			processApexChannel("pupil", data.pupil_keyframes, combineEyePupilTransforms(data.eye_transforms, data.pupil_transforms), "SPLIT")
			processApexChannel("left_pupil", data.left_pupil_keyframes, combineEyePupilTransforms(data.eye_transforms, data.left_pupil_transforms), "SPLIT")
			processApexChannel("right_pupil", data.right_pupil_keyframes, combineEyePupilTransforms(data.eye_transforms, data.right_pupil_transforms), "SPLIT")
		end
		processApexChannel("mouth", data.mouth_keyframes, data.mouth_transforms, "SPLIT")
	else
		if hasDualSwitch then
			processApexChannel("eye", data.eye_keyframes, data.eye_transforms, nil)
			processApexChannel("left_eye", data.left_eye_keyframes, data.left_eye_transforms, nil)
			processApexChannel("right_eye", data.right_eye_keyframes, data.right_eye_transforms, nil)
		elseif isDualEyes then
			processApexChannel("left_eye", data.left_eye_keyframes, data.left_eye_transforms, nil)
			processApexChannel("right_eye", data.right_eye_keyframes, data.right_eye_transforms, nil)
		else
			processApexChannel("eye", data.eye_keyframes, data.eye_transforms, nil)
		end
		if isPupilMode or data.pupil_enabled or hasPupilSwitch then
			processApexChannel("pupil", data.pupil_keyframes, combineEyePupilTransforms(data.eye_transforms, data.pupil_transforms), nil)
			processApexChannel("left_pupil", data.left_pupil_keyframes, combineEyePupilTransforms(data.eye_transforms, data.left_pupil_transforms), nil)
			processApexChannel("right_pupil", data.right_pupil_keyframes, combineEyePupilTransforms(data.eye_transforms, data.right_pupil_transforms), nil)
		end
		processApexChannel("mouth", data.mouth_keyframes, data.mouth_transforms, nil)
	end
	if data.extra_enabled or hasExtraSwitch then
		if type(data.extra_layers) == "table" and #data.extra_layers > 0 then
			for _, exLyr in ipairs(data.extra_layers) do
				local idx = tonumber(exLyr.index) or 1
				local cKey = (idx == 1) and "extra" or ("extra_" .. idx)
				if not CH_MAP[cKey] then
					CH_MAP[cKey] = {
						decal = "RBXExtraDecal_" .. idx,
						part = "RBXExtraPart_" .. idx,
						motor = "ExtraMotor_" .. idx,
						zExtra = 0.036 + (idx - 1) * 0.0005,
					}
				end
				processApexChannel(cKey, exLyr.keyframes, exLyr.transforms, nil)
			end
		else
			processApexChannel("extra", data.extra_keyframes, data.extra_transforms, nil)
		end
	end

	-- Hide original Head.face Decal via Apex props Texture track
	if origDecal and totalKeys > 0 then
		origDecal.Transparency = 0
		local sortedF = {}
		for f in pairs(activeFrames) do table.insert(sortedF, f) end
		table.sort(sortedF)
		if #sortedF == 0 or sortedF[1] > 0 then table.insert(sortedF, 1, 0) end
		local texKeys = {}
		local lastTex = nil
		for _, f in ipairs(sortedF) do
			local tSec = f / apexFps
			local anyOn = false
			local function isOn(track)
				local k = sampleStep(track, tSec)
				return (k ~= nil and k.roblox_texture_url ~= nil and k.roblox_texture_url ~= "")
			end
			if isFull then
				anyOn = animateOrigOnFullFace or isOn(data.face_keyframes)
			elseif isHybrid then
				local sw = sampleStep(data.layer_switch_keyframes, tSec)
				local useSplit = (sw ~= nil and (tonumber(sw.mode) or 0) >= 1)
				if useSplit then
					if hasDualSwitch then
						local dek = sampleStep(data.dual_eyes_keyframes, tSec)
						local isDualNow = (dek ~= nil and dek.enabled == true)
						if isDualNow then
							anyOn = isOn(data.left_eye_keyframes) or isOn(data.right_eye_keyframes) or isOn(data.mouth_keyframes)
						else
							anyOn = isOn(data.eye_keyframes) or isOn(data.mouth_keyframes)
						end
					else
						anyOn = isOn(data.eye_keyframes) or isOn(data.left_eye_keyframes) or isOn(data.right_eye_keyframes) or isOn(data.mouth_keyframes)
					end
				else
					anyOn = animateOrigOnFullFace or isOn(data.face_keyframes)
				end
			else
				if hasDualSwitch then
					local dek = sampleStep(data.dual_eyes_keyframes, tSec)
					local isDualNow = (dek ~= nil and dek.enabled == true)
					if isDualNow then
						anyOn = isOn(data.left_eye_keyframes) or isOn(data.right_eye_keyframes) or isOn(data.mouth_keyframes)
					else
						anyOn = isOn(data.eye_keyframes) or isOn(data.mouth_keyframes)
					end
				else
					anyOn = isOn(data.eye_keyframes) or isOn(data.left_eye_keyframes) or isOn(data.right_eye_keyframes) or isOn(data.mouth_keyframes)
				end
			end
			local texVal = anyOn and "" or origTex
			if texVal ~= lastTex then
				table.insert(texKeys, { frame = f, val = texVal })
				lastTex = texVal
			end
		end
		if #texKeys > 0 then
			upsertApexStringProp(origDecal, "Texture", texKeys)
		end
	end

	-- Phase 3: Optional Body Animation Injection into Apex joints[boneName] (XYZ Euler + continuous unwrap)
	local bodyNote = ""
	if C.includeBodyInInject and C.extractBodyPoseTracks then
		local srcBodyKfs = boundBodyKfs
		if (not srcBodyKfs or not srcBodyKfs.Parent) and rigModel then
			srcBodyKfs = resolveTargetBodyKfs(rigModel)
		end
		if srcBodyKfs and srcBodyKfs:IsA("KeyframeSequence") then
			local bTracks, bBones, bMaxT = C.extractBodyPoseTracks(srcBodyKfs)
			if bBones > 0 then
				payload.joints = payload.joints or {}
				local bodyKeyTotal = 0
				local function unwrapRad(prevA, rawA)
					if prevA == nil then return rawA end
					local diff = rawA - prevA
					while diff > math.pi do rawA -= 2 * math.pi; diff = rawA - prevA end
					while diff < -math.pi do rawA += 2 * math.pi; diff = rawA - prevA end
					return rawA
				end
				local function buildLinearChannel(samples, eps)
					local simp = simplifyApexSamples(samples, eps)
					local outK = {}
					local n = #simp
					for i = 1, n do
						local s = simp[i]
						local hlx, hly = -0.05, 0
						local hrx, hry = 0.05, 0
						if i > 1 then
							local dt = s.t - simp[i - 1].t
							local dv = s.v - simp[i - 1].v
							hlx = -dt / 3
							hly = -dv / 3
						elseif n > 1 then
							hlx = -(simp[2].t - s.t) / 3
						end
						if i < n then
							local dt = simp[i + 1].t - s.t
							local dv = simp[i + 1].v - s.v
							hrx = dt / 3
							hry = dv / 3
						elseif n > 1 then
							hrx = (s.t - simp[n - 1].t) / 3
						end
						table.insert(outK, {
							t = s.t,
							v = s.v,
							handleL = { hlx, hly },
							handleR = { hrx, hry },
						})
					end
					return { keys = outK }
				end
				for boneName, kList in pairs(bTracks) do
					local pxS, pyS, pzS, rxS, ryS, rzS = {}, {}, {}, {}, {}, {}
					local prevRx, prevRy, prevRz = nil, nil, nil
					for _, k in ipairs(kList) do
						local cf = k.cf
						local rawRx, rawRy, rawRz = cf:ToEulerAnglesXYZ()
						local urx = unwrapRad(prevRx, rawRx); prevRx = urx
						local ury = unwrapRad(prevRy, rawRy); prevRy = ury
						local urz = unwrapRad(prevRz, rawRz); prevRz = urz
						table.insert(pxS, { t = k.t, v = cf.X })
						table.insert(pyS, { t = k.t, v = cf.Y })
						table.insert(pzS, { t = k.t, v = cf.Z })
						table.insert(rxS, { t = k.t, v = urx })
						table.insert(ryS, { t = k.t, v = ury })
						table.insert(rzS, { t = k.t, v = urz })
						bodyKeyTotal += 1
					end
					payload.joints[boneName] = {
						rotationMode = "XYZ",
						channels = {
							px = buildLinearChannel(pxS, 1e-4),
							py = buildLinearChannel(pyS, 1e-4),
							pz = buildLinearChannel(pzS, 1e-4),
							rx = buildLinearChannel(rxS, 1e-3),
							ry = buildLinearChannel(ryS, 1e-3),
							rz = buildLinearChannel(rzS, 1e-3),
						},
					}
				end
				if bMaxT > maxTimeSec then maxTimeSec = bMaxT end
				totalKeys += bodyKeyTotal
				bodyNote = string.format(" + Body(%d bones, %d KFs)", bBones, bodyKeyTotal)
			end
		end
	end

	if maxTimeSec > (tonumber(payload.length) or 0) then
		payload.length = math.ceil(maxTimeSec * 100) / 100
		if payload.playTo ~= nil and (tonumber(payload.playTo) or 0) < payload.length then
			payload.playTo = payload.length
		end
	end
	payload.revision = (tonumber(payload.revision) or 0) + 1

	local okEnc, encodedOrErr = pcall(encodeApexSavePayload, payload)
	if not okEnc then
		setStatus(string.format(L("err_apex_decode"), tostring(encodedOrErr)), C.red)
		return
	end
	saveCfg:SetAttribute("Apex_Save", encodedOrErr)
	local rigKind = (rigModel and rigModel:FindFirstChild("UpperTorso")) and "R15" or "R6"
	local spTag = fromSavedPack and (" [Saved Pack: " .. fromSavedPack .. "]") or ""
	print(string.format("[KanirFace -> Apex] OK: %s / %s (%s) | keys=%d | rev=%d | len=%.2fs | srcFps=%s -> dstFps=%d%s%s", rigModel.Name, saveCfg.Name, rigKind, totalKeys, payload.revision, tonumber(payload.length) or 0, tostring(data.fps or "?"), apexFps, bodyNote, spTag))
	Selection:Set({saveCfg})
	setStatus((fromSavedPack and ("[Saved Pack: " .. fromSavedPack .. "] ") or "") .. string.format(L("ok_apex_inject"), rigModel.Name, saveCfg.Name, totalKeys) .. bodyNote, C.green)
	end)
	end
	apexUI.refreshSaves(apexUI.getSelectedSave())
	local _sv = apexUI.getSelectedSave()
	if not _sv or not C.fpsGuard then _doInject(); return end
	C.fpsGuard.checkAndRun("Apex", _sv.Name, C.peekSaveFps("Apex", _sv), _doInject)
end)
end

-- ============================================================================
-- PHASE ANIMATOR INTEGRATION (PhaseCompactV2 JSON in ServerStorage.PhaseAnimatorSaves)
-- ============================================================================
do
local function round4(n)
	return math.floor(n * 10000 + 0.5) / 10000
end

local function makePhaseId(prefix)
	local hex = string.lower(string.gsub(HttpService:GenerateGUID(false), "-", ""))
	return prefix .. "_" .. hex
end

local function buildPhaseFullPath(inst)
	local parts = {}
	local cur = inst
	while cur and cur ~= game do
		table.insert(parts, 1, cur.Name)
		cur = cur.Parent
	end
	return table.concat(parts, "/")
end

local function encodePhaseCFrame(cf)
	local x, y, z, r00, r01, r02, r10, r11, r12, r20, r21, r22 = cf:GetComponents()
	if math.abs(x) < 1e-4 and math.abs(y) < 1e-4 and math.abs(z) < 1e-4
		and r00 > 0.9999 and r11 > 0.9999 and r22 > 0.9999 then
		return "i"
	end
	return {
		round4(x), round4(y), round4(z),
		round4(r00), round4(r01), round4(r02),
		round4(r10), round4(r11), round4(r12),
		round4(r20), round4(r21), round4(r22),
	}
end

phaseUI.refreshBtn.MouseButton1Click:Connect(function()
	phaseUI.refreshSaves(phaseUI.getSelectedSave())
end)

phaseUI.nextBtn.MouseButton1Click:Connect(function()
	if #phaseUI.savesList == 0 then
		phaseUI.refreshSaves()
	end
	if #phaseUI.savesList > 0 then
		phaseUI.saveIndex = (phaseUI.saveIndex % #phaseUI.savesList) + 1
		phaseUI.refreshSaves(phaseUI.savesList[phaseUI.saveIndex])
	end
end)

phaseUI.injectBtn.MouseButton1Click:Connect(function()
	local function _doInject()
	C.runSafe("Phase", function()
	local fromSavedPack = C.activeSavedPackName
	stopPreview(true)
	phaseUI.refreshSaves(phaseUI.getSelectedSave())
	local saveFolder = phaseUI.getSelectedSave()
	if not saveFolder then
		setStatus(L("err_phase_none"), C.amber)
		return
	end

	local dataVal = saveFolder:FindFirstChild("Data")
	if not dataVal or not dataVal:IsA("StringValue") then
		setStatus(string.format(L("err_phase_decode"), "Missing Data StringValue"), C.red)
		return
	end

	local faceData = loadFaceData()
	if not faceData then
		setStatus(L("err_json"), C.red)
		return
	end

	-- Support single-string Data, native 180KB DataChunks (__PHASE_ANIMATOR_CHUNKED_V2__), and _PhaseSaveJournalV1 revisions!
	local function readPhaseRawAndLedger(rootFolder)
		local targetCont = rootFolder
		local dVal = rootFolder:FindFirstChild("Data")
		if dVal and dVal:IsA("StringValue") and dVal.Value == "__PHASE_ANIMATOR_SAVE_JOURNAL_V1__" then
			local jf = rootFolder:FindFirstChild("_PhaseSaveJournalV1")
			if jf and jf:IsA("Folder") then
				local activeName = tostring(rootFolder:GetAttribute("PhaseAnimatorActiveRevision") or "")
				local rev = (activeName ~= "") and jf:FindFirstChild(activeName) or nil
				if not rev then
					local bestSeq = -1
					for _, ch in ipairs(jf:GetChildren()) do
						if ch:IsA("Folder") then
							local seq = tonumber(ch:GetAttribute("PhaseAnimatorRevisionSequence")) or 0
							if seq > bestSeq then bestSeq = seq; rev = ch end
						end
					end
				end
				if rev then
					targetCont = rev
					dVal = rev:FindFirstChild("Data")
				end
			end
		end
		if not dVal or not dVal:IsA("StringValue") then
			return nil, nil, "Missing Data StringValue"
		end
		local rawStr = dVal.Value
		if rawStr == "__PHASE_ANIMATOR_CHUNKED_V2__" or dVal:GetAttribute("Chunked") == true then
			local cf = targetCont:FindFirstChild("DataChunks")
			if not cf or not cf:IsA("Folder") then
				return nil, nil, "Missing DataChunks folder"
			end
			local chunks = {}
			for _, ch in ipairs(cf:GetChildren()) do
				if ch:IsA("StringValue") then table.insert(chunks, ch) end
			end
			table.sort(chunks, function(a, b) return a.Name < b.Name end)
			local parts = table.create(#chunks)
			for i, ch in ipairs(chunks) do parts[i] = ch.Value end
			rawStr = table.concat(parts)
		end
		return rawStr, targetCont:FindFirstChild("PhaseRefLedger"), nil
	end

	local rawJsonStr, sourceLedger, readErr = readPhaseRawAndLedger(saveFolder)
	if not rawJsonStr then
		setStatus(string.format(L("err_phase_decode"), tostring(readErr)), C.red)
		return
	end

	local okDec, payload = pcall(function()
		return HttpService:JSONDecode(rawJsonStr)
	end)
	if not okDec or type(payload) ~= "table" or type(payload.t) ~= "table" then
		setStatus(string.format(L("err_phase_decode"), tostring(payload)), C.red)
		return
	end

	local ledger = saveFolder:FindFirstChild("PhaseRefLedger")
	if not ledger then
		if sourceLedger and sourceLedger:IsA("Folder") then
			ledger = sourceLedger:Clone()
			ledger.Parent = saveFolder
		else
			ledger = Instance.new("Folder")
			ledger.Name = "PhaseRefLedger"
			ledger.Parent = saveFolder
		end
	end

	payload.rf = type(payload.rf) == "table" and payload.rf or { mode = "object-path-ledger", tokenPrefix = "phase-ref:", v = 1, paths = {} }
	payload.rf.paths = type(payload.rf.paths) == "table" and payload.rf.paths or {}
	local tokenPrefix = tostring(payload.rf.tokenPrefix or "phase-ref:")

	local function resolvePhaseRef(token)
		if type(token) ~= "string" then return nil end
		if string.sub(token, 1, #tokenPrefix) == tokenPrefix then
			local refName = string.sub(token, #tokenPrefix + 1)
			local ov = ledger:FindFirstChild(refName)
			if ov and ov:IsA("ObjectValue") then
				return ov.Value
			end
		end
		return nil
	end

	local function stampPhaseRefAttrs(ov, inst, pth)
		if not ov or not inst then return end
		if type(ov:GetAttribute("StableGuid")) ~= "string" or ov:GetAttribute("StableGuid") == "" then
			local hex = string.lower(string.gsub(HttpService:GenerateGUID(false), "-", ""))
			ov:SetAttribute("StableGuid", "ref-" .. hex)
		end
		ov:SetAttribute("DisplayName", inst.Name)
		if pth and pth ~= "" then
			ov:SetAttribute("OldPath", pth)
		end
		ov:SetAttribute("ClassName", inst.ClassName)
	end

	local function ensurePhaseRef(inst)
		if not inst then return nil end
		local pth = buildPhaseFullPath(inst)
		for _, ov in ipairs(ledger:GetChildren()) do
			if ov:IsA("ObjectValue") and ov.Value == inst then
				stampPhaseRefAttrs(ov, inst, pth)
				if pth ~= "" then payload.rf.paths[pth] = ov.Name end
				return tokenPrefix .. ov.Name
			end
		end
		-- Check if path already has a refId in payload.rf.paths; reuse it if ledger slot is free
		if pth ~= "" and type(payload.rf.paths[pth]) == "string" then
			local existingName = payload.rf.paths[pth]
			local existingOv = ledger:FindFirstChild(existingName)
			if not existingOv then
				local ov = Instance.new("ObjectValue")
				ov.Name = existingName
				ov.Value = inst
				stampPhaseRefAttrs(ov, inst, pth)
				ov.Parent = ledger
				return tokenPrefix .. existingName
			elseif existingOv:IsA("ObjectValue") and existingOv.Value == nil then
				existingOv.Value = inst
				stampPhaseRefAttrs(existingOv, inst, pth)
				return tokenPrefix .. existingName
			end
		end
		local maxN = 0
		for _, ov in ipairs(ledger:GetChildren()) do
			local n = tonumber(string.match(ov.Name, "^r(%d+)$"))
			if n and n > maxN then maxN = n end
		end
		for _, refName in pairs(payload.rf.paths) do
			local n = tonumber(string.match(tostring(refName), "^r(%d+)$"))
			if n and n > maxN then maxN = n end
		end
		local newName = string.format("r%04d", maxN + 1)
		local ov = Instance.new("ObjectValue")
		ov.Name = newName
		ov.Value = inst
		stampPhaseRefAttrs(ov, inst, pth)
		ov.Parent = ledger
		if pth ~= "" then payload.rf.paths[pth] = newName end
		return tokenPrefix .. newName
	end

	-- Find target Rig from the "R" track in Phase save (fallback to current selection)
	local rigModel = nil
	local rigTrackIdx = 1
	for idx, tr in ipairs(payload.t) do
		if tr[1] == "R" then
			rigTrackIdx = idx
			local resolved = resolvePhaseRef(tr[2])
			if resolved and resolved:IsA("Model") then
				rigModel = resolved
			end
			break
		end
	end
	local head = rigModel and rigModel:FindFirstChild("Head") or nil
	if not head then
		local selHead, selRig = findHeadFromSelection()
		head, rigModel = selHead, selRig
	end
	if not head or not rigModel then
		setStatus(L("err_no_head"), C.red)
		return
	end

	if ensurePluginExtraLayersFromData then
		ensurePluginExtraLayersFromData(head, faceData)
	end

	local phaseFps = tonumber(payload.f) or 60
	local lim = (faceData.limit_enabled == true)
	local isFull = (faceData.mode == "FULL")
	local isHybrid = (faceData.mode == "HYBRID")
	local isPupilMode = (faceData.mode == "PUPIL_EYE")
	local hasDualSwitch = (not isPupilMode) and (type(faceData.dual_eyes_keyframes) == "table" and #faceData.dual_eyes_keyframes > 0)
	local isDualEyes = (not isPupilMode) and (
		(faceData.dual_eyes == true)
		or (type(faceData.left_eye_keyframes) == "table" and #faceData.left_eye_keyframes > 0)
		or (type(faceData.right_eye_keyframes) == "table" and #faceData.right_eye_keyframes > 0)
	)
	local hasPupilSwitch = (not isPupilMode) and (type(faceData.pupil_enabled_keyframes) == "table" and #faceData.pupil_enabled_keyframes > 0)
	local hasExtraSwitch = (type(faceData.extra_enabled_keyframes) == "table" and #faceData.extra_enabled_keyframes > 0)

	local function trackHasMove(tfList)
		if type(tfList) ~= "table" then return false end
		for _, k in ipairs(tfList) do
			if isPluginTransformMoved(k.x, k.y, k.sx, k.sy, k.rot) then return true end
		end
		return false
	end

	local origDecal = findOriginalFaceDecal(head)
	local origTex = ""
	if origDecal then
		origTex = head:GetAttribute("FaceAnim_OrigTex") or ""
		if origTex == "" and origDecal.Texture ~= "" then
			origTex = origDecal.Texture
			head:SetAttribute("FaceAnim_OrigTex", origTex)
		end
	end

	local mesh = head:FindFirstChildOfClass("SpecialMesh")
	local xScale = (mesh and mesh.Scale.X) or 1.0
	local yScale = (mesh and mesh.Scale.Y) or 1.0
	local headH = head.Size.Y * yScale
	local baseW = (mesh and (head.Size.Z * xScale) or head.Size.X) * 0.81
	local baseH = headH * 0.81

	local maxFrame = tonumber(payload.d) or 0
	local function noteFrame(f)
		if f > maxFrame then maxFrame = f end
	end

	-- Compact unique key IDs with Phase's native "key_" prefix (keeps JSON under 200KB StringValue cap)
	local keySeq = 0
	local function nextKeyId()
		keySeq += 1
		return "key_" .. tostring(keySeq)
	end

	local function buildDensePhaseTransformList(tfList)
		if type(tfList) ~= "table" or #tfList == 0 then return {} end
		local sorted = {}
		for _, k in ipairs(tfList) do table.insert(sorted, k) end
		table.sort(sorted, function(a, b) return (tonumber(a.time_sec) or 0) < (tonumber(b.time_sec) or 0) end)

		local out = {}
		local lastFrame = -1
		local function pushSample(frameNum, nx, ny, rot, sx, sy)
			if frameNum == lastFrame and #out > 0 then
				out[#out] = { frameNum = frameNum, x = nx, y = ny, rot = rot, sx = sx, sy = sy }
				return
			end
			lastFrame = frameNum
			table.insert(out, { frameNum = frameNum, x = nx, y = ny, rot = rot, sx = sx, sy = sy })
		end

		for i = 1, #sorted do
			local a = sorted[i]
			local tA = tonumber(a.time_sec) or 0
			local fA = math.max(0, math.floor(tA * phaseFps + 0.5))
			local nxA = tonumber(a.x) or 0
			local nyA = tonumber(a.y) or 0
			local rotA = tonumber(a.rot) or 0
			local sxA = tonumber(a.sx) or 1
			local syA = tonumber(a.sy) or 1
			if lim then
				nxA = clamp(nxA, -LIMIT_X, LIMIT_X)
				nyA = clamp(nyA, -LIMIT_Y, LIMIT_Y)
			end
			pushSample(fA, nxA, nyA, rotA, sxA, syA)

			if i < #sorted then
				local b = sorted[i + 1]
				local tB = tonumber(b.time_sec) or 0
				local fB = math.max(0, math.floor(tB * phaseFps + 0.5))
				local nxB = tonumber(b.x) or 0
				local nyB = tonumber(b.y) or 0
				local rotB = tonumber(b.rot) or 0
				local sxB = tonumber(b.sx) or 1
				local syB = tonumber(b.sy) or 1
				if lim then
					nxB = clamp(nxB, -LIMIT_X, LIMIT_X)
					nyB = clamp(nyB, -LIMIT_Y, LIMIT_Y)
				end
				-- Subdivide large orbit/rotation spans (> ~55 deg) so 360-deg orbits wrap smoothly without shortest-arc flip
				local yawA, yawB = nxA * 1.48, nxB * 1.48
				local angSpan = math.abs(yawB - yawA) + math.abs(rotB - rotA)
				if angSpan > 0.95 and (fB - fA) > 1 then
					local steps = math.min(fB - fA, math.max(2, math.ceil(angSpan / 0.95)))
					for s = 1, steps - 1 do
						local fMid = math.floor(fA + (fB - fA) * (s / steps) + 0.5)
						if fMid > lastFrame and fMid < fB then
							local u = (fMid - fA) / (fB - fA)
							pushSample(
								fMid,
								nxA + (nxB - nxA) * u,
								nyA + (nyB - nyA) * u,
								rotA + (rotB - rotA) * u,
								sxA + (sxB - sxA) * u,
								syA + (syB - syA) * u
							)
						end
					end
				end
			end
		end
		return out
	end

	local function findHeadJointMeta()
		for _, tr in ipairs(payload.t) do
			if tr[1] == "J" and tr[4] == "Head" and type(tr[13]) == "table" then
				return tr[13].id, tostring(tr[11] or "HumanoidRootPart/Torso/Head")
			end
		end
		local rigMeta = payload.t[rigTrackIdx] and payload.t[rigTrackIdx][5]
		return (type(rigMeta) == "table" and rigMeta.id) or makePhaseId("rig"), "HumanoidRootPart/Torso/Head"
	end

	local function findOrCreateJointTrack(motorName, partName, motorInst)
		for idx, tr in ipairs(payload.t) do
			if tr[1] == "J" and (tr[3] == motorName or tr[4] == partName) then
				return tr, idx
			end
		end
		if not motorInst then return nil, nil end
		local headJointId, headPath = findHeadJointMeta()
		local mRef = ensurePhaseRef(motorInst)
		local jId = makePhaseId("joint")
		local newTr = {
			[1] = "J",
			[2] = rigTrackIdx,
			[3] = motorName,
			[4] = partName,
			[5] = "Head",
			[6] = "c",
			[7] = {},
			[11] = headPath .. "/" .. partName,
			[12] = mRef,
			[13] = { pi = headJointId, dp = 3, id = jId, dc = "i", si = jId },
		}
		table.insert(payload.t, newTr)
		return newTr, #payload.t
	end

	local function injectPhaseJointAndScale(partName, motorName, fp, motorInst, tfList)
		local dense = buildDensePhaseTransformList(tfList)
		if #dense == 0 then return 0 end

		local jointTr, jointIdx = findOrCreateJointTrack(motorName, partName, motorInst)
		if not jointTr then return 0 end

		local jointKeys = {}
		local sizeKeys = {}
		local hasScale = false

		-- Lossless deduplication: skip middle samples where pose/scale is identical to both neighbors
		local nDense = #dense
		local function samePose(a, b)
			return math.abs(a.x - b.x) < 1e-4 and math.abs(a.y - b.y) < 1e-4 and math.abs(a.rot - b.rot) < 1e-4
		end
		local function sameScale(a, b)
			return math.abs(a.sx - b.sx) < 0.002 and math.abs(a.sy - b.sy) < 0.002
		end

		local baseC1 = (motorInst and motorInst:IsA("Motor6D")) and motorInst.C1 or CFrame.new()
		local prevPoseF = 0
		local prevScaleF = 0
		for i = 1, nDense do
			local k = dense[i]
			local f = k.frameNum
			noteFrame(f)

			local keepPose = (i == 1 or i == nDense) or not (samePose(dense[i - 1], k) and samePose(k, dense[i + 1]))
			if keepPose then
				local yaw = k.x * 1.48
				local yPos = k.y * headH * 0.85
				local roll = k.rot
				local cf = CFrame.Angles(0, yaw, 0) * CFrame.new(0, yPos, 0) * CFrame.Angles(0, 0, roll)
				local encTf = encodePhaseCFrame(cf)
				local encC1 = (encTf == "i") and false or encodePhaseCFrame(baseC1 * cf:Inverse())
				local deltaPoseF = math.max(0, f - prevPoseF)
				prevPoseF = f
				table.insert(jointKeys, {
					deltaPoseF, encTf,
					false, false, false, false, false, false, false, encC1,
					false, false, false, false, false, false,
					nextKeyId(),
				})
			end

			if math.abs(k.sx - 1) > 0.005 or math.abs(k.sy - 1) > 0.005 then
				hasScale = true
			end
			local keepScale = (i == 1 or i == nDense) or not (sameScale(dense[i - 1], k) and sameScale(k, dense[i + 1]))
			if keepScale then
				local szVal = { "v", round4(baseW * k.sx), round4(baseH * k.sy), 0.001 }
				local deltaScaleF = math.max(0, f - prevScaleF)
				prevScaleF = f
				table.insert(sizeKeys, {
					deltaScaleF, szVal,
					false, false, false, false, false, false, false, false, false, false, false, false, false, false,
					nextKeyId(),
				})
			end
		end

		jointTr[7] = jointKeys

		if hasScale and fp then
			local partRef = ensurePhaseRef(fp)
			local sizeTr = nil
			for _, tr in ipairs(payload.t) do
				if tr[1] == "P" and tr[2] == partRef and tr[3] == "Size" then
					sizeTr = tr
					break
				end
			end
			local defVal = { "v", round4(baseW), round4(baseH), 0.001 }
			if sizeTr then
				sizeTr[6] = sizeKeys
			else
				local jointMeta = type(jointTr[13]) == "table" and jointTr[13] or {}
				local propId = makePhaseId("prop")
				local propsId = makePhaseId("props")
				local sdList = {}
				local partDecal = fp:FindFirstChildOfClass("Decal")
				if partDecal then
					local decRef = ensurePhaseRef(partDecal)
					if decRef then
						table.insert(sdList, { decRef, { "c", 1, 1, 1 }, 0 })
					end
				end
				local newSizeTr = {
					[1] = "P",
					[2] = partRef,
					[3] = "Size",
					[5] = defVal,
					[6] = sizeKeys,
					[7] = "Vector3",
					[10] = "Scale",
					[11] = rigTrackIdx,
					[12] = { partRef },
					[13] = { defVal },
					[15] = {
						pi = propsId,
						dp = 5,
						si = propId,
						id = propId,
						dc = "i",
						po = jointMeta.id or makePhaseId("joint"),
						sd = sdList,
					},
					[16] = jointIdx,
				}
				table.insert(payload.t, newSizeTr)
			end
		end

		return #jointKeys
	end

	local itemPropsGroupByRef = {}
	local function upsertPhaseItemProp(targetInst, propName, propType, defTaggedVal, keyEntries)
		if not targetInst or #keyEntries == 0 then return end
		local refToken = ensurePhaseRef(targetInst)
		if not refToken then return end

		local itemTr, itemIdx = nil, nil
		for idx, tr in ipairs(payload.t) do
			if tr[1] == "I" and tr[2] == refToken then
				itemTr, itemIdx = tr, idx
				break
			end
		end
		if not itemTr then
			local itemId = makePhaseId("item")
			itemTr = {
				[1] = "I",
				[2] = refToken,
				[3] = targetInst.Name,
				[7] = { id = itemId, si = itemId, ip = refToken },
				[8] = {},
			}
			table.insert(payload.t, itemTr)
			itemIdx = #payload.t
		end
		local itemMeta = type(itemTr[7]) == "table" and itemTr[7] or {}
		local itemId = itemMeta.id or makePhaseId("item")

		local tag = (propType == "number") and "n" or "s"
		local keysOut = {}
		local prevPropF = 0
		for _, k in ipairs(keyEntries) do
			local f = tonumber(k.frame) or 0
			noteFrame(f)
			local deltaF = math.max(0, f - prevPropF)
			prevPropF = f
			local valTagged = (tag == "n") and { "n", tonumber(k.val) or 0 } or { "s", tostring(k.val or "") }
			table.insert(keysOut, {
				deltaF, valTagged,
				"n", "-",
				false, false, false, false, false, false, false, false, false, false, false, false,
				nextKeyId(),
			})
		end

		local propTr = nil
		for _, tr in ipairs(payload.t) do
			if tr[1] == "P" and tr[2] == refToken and tr[3] == propName then
				propTr = tr
				break
			end
		end
		if propTr then
			propTr[6] = keysOut
		else
			local propId = makePhaseId("prop")
			local propsId = itemPropsGroupByRef[refToken]
			if not propsId then
				propsId = makePhaseId("props")
				itemPropsGroupByRef[refToken] = propsId
			end
			local newPropTr = {
				[1] = "P",
				[2] = refToken,
				[3] = propName,
				[5] = defTaggedVal,
				[6] = keysOut,
				[7] = propType,
				[10] = propName,
				[11] = itemIdx,
				[12] = { refToken },
				[13] = { defTaggedVal },
				[15] = {
					pi = propsId,
					dp = 2,
					id = propId,
					dc = "i",
					po = itemId,
					si = propId,
				},
				[16] = itemIdx,
			}
			table.insert(payload.t, newPropTr)
		end
	end

	local function upsertPhaseStringProp(targetInst, propName, keyEntries)
		upsertPhaseItemProp(targetInst, propName, "string", { "s", "" }, keyEntries)
	end

	local function upsertPhaseNumberProp(targetInst, propName, defNum, keyEntries)
		upsertPhaseItemProp(targetInst, propName, "number", { "n", defNum or 0 }, keyEntries)
	end

	local totalKeys = 0
	local activeFrames = {}
	local CH_MAP = {
		face = { decal = "RBXFullFaceDecal", part = "RBXFullFacePart", motor = "FullFaceMotor", zExtra = 0.015 },
		eye = { decal = "RBXEyeDecal", part = "RBXEyePart", motor = "EyeMotor", zExtra = 0.018 },
		left_eye = { decal = "RBXLeftEyeDecal", part = "RBXLeftEyePart", motor = "LeftEyeMotor", zExtra = 0.019 },
		right_eye = { decal = "RBXRightEyeDecal", part = "RBXRightEyePart", motor = "RightEyeMotor", zExtra = 0.020 },
		pupil = { decal = "RBXPupilDecal", part = "RBXPupilPart", motor = "PupilMotor", zExtra = 0.032 },
		left_pupil = { decal = "RBXLeftPupilDecal", part = "RBXLeftPupilPart", motor = "LeftPupilMotor", zExtra = 0.0324 },
		right_pupil = { decal = "RBXRightPupilDecal", part = "RBXRightPupilPart", motor = "RightPupilMotor", zExtra = 0.0328 },
		mouth = { decal = "RBXMouthDecal", part = "RBXMouthPart", motor = "MouthMotor", zExtra = 0.022 },
		extra = { decal = "RBXExtraDecal", part = "RBXExtraPart", motor = "ExtraMotor", zExtra = 0.036 },
	}

	local faceHasMove = trackHasMove(faceData.face_transforms)
	local animateOrigOnFullFace = faceHasMove and (origTex ~= "")

	local function processPhaseChannel(chKey, kfList, tfList, hybridRole)
		local hasKfList = (type(kfList) == "table" and #kfList > 0)
		local hasMove = trackHasMove(tfList)
		if not hasKfList and not (chKey == "face" and animateOrigOnFullFace) then return end
		local info = CH_MAP[chKey]
		local targetObj = nil
		local targetProp = "Texture"
		if hasMove or not isPluginCleanDecalMode(head) then
			head:SetAttribute("FaceAnim_SetupMode", "MOTOR6D")
			local fp, mot, dec = ensurePluginMotorDecalLayer(head, info.part, info.motor, info.zExtra)
			local sg = fp and fp:FindFirstChild("FaceLayerGui")
			local img = sg and sg:FindFirstChild("Img")
			if sg and img and img:IsA("ImageLabel") then
				sg.Enabled = true
				if dec then dec.Texture = ""; dec.Transparency = 1 end
				targetObj = img
				targetProp = "Image"
			else
				targetObj = dec
				targetProp = "Texture"
			end
			if hasMove then
				totalKeys += injectPhaseJointAndScale(info.part, info.motor, fp, mot, tfList)
			end
		else
			targetObj = ensurePluginCleanDecalLayer(head, info.decal, chKey == "face" and 2 or (chKey == "mouth" and 4 or 3))
		end
		if not targetObj then return end

		local propKeys = {}
		local isPupilCh = (chKey == "pupil" or chKey == "left_pupil" or chKey == "right_pupil")
		local isExtraCh = (chKey == "extra" or chKey:sub(1, 6) == "extra_")
		local useSwitchGate = (hybridRole and type(faceData.layer_switch_keyframes) == "table" and #faceData.layer_switch_keyframes > 0)
		local useDualGate = hasDualSwitch and (chKey == "eye" or chKey == "left_eye" or chKey == "right_eye")
		local usePupilGate = isPupilCh and (hasPupilSwitch or isHybrid)
		local useExtraGate = isExtraCh and hasExtraSwitch
		if useSwitchGate or useDualGate or usePupilGate or useExtraGate then
			local fSet = { [0] = true }
			if hasKfList then
				for _, kf in ipairs(kfList) do
					local f = math.max(0, math.floor((tonumber(kf.time_sec) or 0) * phaseFps + 0.5))
					fSet[f] = true
				end
			end
			if useSwitchGate or (isPupilCh and isHybrid) then
				for _, skf in ipairs(faceData.layer_switch_keyframes or {}) do
					local f = math.max(0, math.floor((tonumber(skf.time_sec) or 0) * phaseFps + 0.5))
					fSet[f] = true
				end
			end
			if useDualGate then
				for _, dkf in ipairs(faceData.dual_eyes_keyframes) do
					local f = math.max(0, math.floor((tonumber(dkf.time_sec) or 0) * phaseFps + 0.5))
					fSet[f] = true
				end
			end
			if usePupilGate and hasPupilSwitch then
				for _, pkf in ipairs(faceData.pupil_enabled_keyframes) do
					local f = math.max(0, math.floor((tonumber(pkf.time_sec) or 0) * phaseFps + 0.5))
					fSet[f] = true
				end
			end
			if useExtraGate then
				for _, xkf in ipairs(faceData.extra_enabled_keyframes) do
					local f = math.max(0, math.floor((tonumber(xkf.time_sec) or 0) * phaseFps + 0.5))
					fSet[f] = true
				end
			end
			local sortedF = {}
			for f in pairs(fSet) do table.insert(sortedF, f) end
			table.sort(sortedF)
			local lastVal = nil
			for _, f in ipairs(sortedF) do
				local tSec = f / phaseFps
				local allowed = true
				if useSwitchGate then
					local sw = sampleStep(faceData.layer_switch_keyframes, tSec)
					local useSplit = (sw ~= nil and (tonumber(sw.mode) or 0) >= 1)
					allowed = (hybridRole == "SPLIT" and useSplit) or (hybridRole == "FULL" and not useSplit)
				end
				if allowed and useDualGate then
					local dek = sampleStep(faceData.dual_eyes_keyframes, tSec)
					local isDualNow = (dek ~= nil and dek.enabled == true)
					allowed = (chKey == "eye") and (not isDualNow) or isDualNow
				end
				if allowed and usePupilGate then
					local puNow = (faceData.pupil_enabled == true)
					local sw = isHybrid and sampleStep(faceData.layer_switch_keyframes, tSec) or nil
					if sw and (tonumber(sw.mode) or 0) == 2 then
						puNow = true
					elseif hasPupilSwitch then
						local pek = sampleStep(faceData.pupil_enabled_keyframes, tSec)
						puNow = (pek ~= nil and pek.enabled == true)
					end
					allowed = puNow
				end
				if allowed and useExtraGate then
					local xek = sampleStep(faceData.extra_enabled_keyframes, tSec)
					allowed = (xek ~= nil and xek.enabled == true)
				end
				local chAct = hasKfList and sampleStep(kfList, tSec) or nil
				local url = (allowed and chAct and chAct.roblox_texture_url) or ""
				if allowed and chKey == "face" and animateOrigOnFullFace and url == "" then
					url = origTex
				end
				if url ~= lastVal then
					table.insert(propKeys, { frame = f, val = url })
					activeFrames[f] = true
					lastVal = url
				end
			end
		else
			if hasKfList then
				for _, kf in ipairs(kfList) do
					local tSec = tonumber(kf.time_sec) or 0
					local f = math.max(0, math.floor(tSec * phaseFps + 0.5))
					local url = kf.roblox_texture_url or ""
					if chKey == "face" and animateOrigOnFullFace and url == "" then
						url = origTex
					end
					table.insert(propKeys, { frame = f, val = url })
					activeFrames[f] = true
				end
			end
			table.sort(propKeys, function(a, b) return a.frame < b.frame end)
			local initUrl = (chKey == "face" and animateOrigOnFullFace) and origTex or ""
			if #propKeys == 0 or propKeys[1].frame > 0 then
				table.insert(propKeys, 1, { frame = 0, val = initUrl })
				activeFrames[0] = true
			end
		end
		if #propKeys > 0 then
			upsertPhaseStringProp(targetObj, targetProp, propKeys)
			-- Also drive Decal.Transparency / ImageLabel.ImageTransparency (0 when visible, 1 when empty)
			local transProp = (targetProp == "Image") and "ImageTransparency" or "Transparency"
			local transKeys = {}
			local lastTr = nil
			for _, pk in ipairs(propKeys) do
				local trVal = (pk.val ~= nil and pk.val ~= "") and 0 or 1
				if trVal ~= lastTr then
					table.insert(transKeys, { frame = pk.frame, val = trVal })
					lastTr = trVal
				end
			end
			if #transKeys > 0 then
				upsertPhaseNumberProp(targetObj, transProp, 0, transKeys)
			end
			-- Ensure Phase Animator's full native Decal property set (Face & Color3) exists under the Item track
			if targetObj:IsA("Decal") then
				local refToken = ensurePhaseRef(targetObj)
				local itemIdx, itemId = nil, nil
				for idx, tr in ipairs(payload.t) do
					if tr[1] == "I" and tr[2] == refToken then
						itemIdx = idx
						itemId = type(tr[7]) == "table" and tr[7].id or nil
						break
					end
				end
				if itemIdx and itemId then
					local propsId = itemPropsGroupByRef[refToken] or makePhaseId("props")
					itemPropsGroupByRef[refToken] = propsId
					local function ensureEmptyDecalProp(pName, pType, defTag)
						for _, tr in ipairs(payload.t) do
							if tr[1] == "P" and tr[2] == refToken and tr[3] == pName then return end
						end
						local pid = makePhaseId("prop")
						table.insert(payload.t, {
							[1] = "P", [2] = refToken, [3] = pName,
							[5] = defTag, [6] = {}, [7] = pType, [10] = pName, [11] = itemIdx,
							[12] = { refToken }, [13] = { defTag },
							[15] = { pi = propsId, dp = 2, id = pid, dc = "i", po = itemId, si = pid },
							[16] = itemIdx,
						})
					end
					ensureEmptyDecalProp("Face", "EnumItem", { "e", "NormalId", "Front" })
					ensureEmptyDecalProp("Color3", "Color3", { "c", 1, 1, 1 })
				end
			end
			totalKeys += #propKeys
		end
	end

	local function combineEyePupilTransforms(eyeTfs, pupilTfs)
		if type(eyeTfs) ~= "table" or #eyeTfs == 0 then return pupilTfs end
		if type(pupilTfs) ~= "table" or #pupilTfs == 0 then return eyeTfs end
		local tSet = {}
		for _, k in ipairs(eyeTfs) do tSet[tonumber(k.time_sec) or 0] = true end
		for _, k in ipairs(pupilTfs) do tSet[tonumber(k.time_sec) or 0] = true end
		local times = {}
		for ts in pairs(tSet) do table.insert(times, ts) end
		table.sort(times)
		local out = {}
		for _, ts in ipairs(times) do
			local ex, ey, esx, esy, erot = sampleTransform(eyeTfs, ts)
			local px, py, psx, psy, prot = sampleTransform(pupilTfs, ts)
			table.insert(out, {
				time_sec = ts,
				x = ex + px, y = ey + py,
				sx = esx * psx, sy = esy * psy,
				rot = erot + prot,
			})
		end
		return out
	end

	if isFull then
		processPhaseChannel("face", faceData.face_keyframes, faceData.face_transforms, nil)
	elseif isHybrid then
		processPhaseChannel("face", faceData.face_keyframes, faceData.face_transforms, "FULL")
		if hasDualSwitch then
			processPhaseChannel("eye", faceData.eye_keyframes, faceData.eye_transforms, "SPLIT")
			processPhaseChannel("left_eye", faceData.left_eye_keyframes, faceData.left_eye_transforms, "SPLIT")
			processPhaseChannel("right_eye", faceData.right_eye_keyframes, faceData.right_eye_transforms, "SPLIT")
		elseif isDualEyes then
			processPhaseChannel("left_eye", faceData.left_eye_keyframes, faceData.left_eye_transforms, "SPLIT")
			processPhaseChannel("right_eye", faceData.right_eye_keyframes, faceData.right_eye_transforms, "SPLIT")
		else
			processPhaseChannel("eye", faceData.eye_keyframes, faceData.eye_transforms, "SPLIT")
		end
		if faceData.pupil_enabled or hasPupilSwitch then
			processPhaseChannel("pupil", faceData.pupil_keyframes, combineEyePupilTransforms(faceData.eye_transforms, faceData.pupil_transforms), "SPLIT")
			processPhaseChannel("left_pupil", faceData.left_pupil_keyframes, combineEyePupilTransforms(faceData.eye_transforms, faceData.left_pupil_transforms), "SPLIT")
			processPhaseChannel("right_pupil", faceData.right_pupil_keyframes, combineEyePupilTransforms(faceData.eye_transforms, faceData.right_pupil_transforms), "SPLIT")
		end
		processPhaseChannel("mouth", faceData.mouth_keyframes, faceData.mouth_transforms, "SPLIT")
	else
		if hasDualSwitch then
			processPhaseChannel("eye", faceData.eye_keyframes, faceData.eye_transforms, nil)
			processPhaseChannel("left_eye", faceData.left_eye_keyframes, faceData.left_eye_transforms, nil)
			processPhaseChannel("right_eye", faceData.right_eye_keyframes, faceData.right_eye_transforms, nil)
		elseif isDualEyes then
			processPhaseChannel("left_eye", faceData.left_eye_keyframes, faceData.left_eye_transforms, nil)
			processPhaseChannel("right_eye", faceData.right_eye_keyframes, faceData.right_eye_transforms, nil)
		else
			processPhaseChannel("eye", faceData.eye_keyframes, faceData.eye_transforms, nil)
		end
		if isPupilMode or faceData.pupil_enabled or hasPupilSwitch then
			processPhaseChannel("pupil", faceData.pupil_keyframes, combineEyePupilTransforms(faceData.eye_transforms, faceData.pupil_transforms), nil)
			processPhaseChannel("left_pupil", faceData.left_pupil_keyframes, combineEyePupilTransforms(faceData.eye_transforms, faceData.left_pupil_transforms), nil)
			processPhaseChannel("right_pupil", faceData.right_pupil_keyframes, combineEyePupilTransforms(faceData.eye_transforms, faceData.right_pupil_transforms), nil)
		end
		processPhaseChannel("mouth", faceData.mouth_keyframes, faceData.mouth_transforms, nil)
	end
	if faceData.extra_enabled or hasExtraSwitch then
		if type(faceData.extra_layers) == "table" and #faceData.extra_layers > 0 then
			for _, exLyr in ipairs(faceData.extra_layers) do
				local idx = tonumber(exLyr.index) or 1
				local cKey = (idx == 1) and "extra" or ("extra_" .. idx)
				if not CH_MAP[cKey] then
					CH_MAP[cKey] = {
						decal = "RBXExtraDecal_" .. idx,
						part = "RBXExtraPart_" .. idx,
						motor = "ExtraMotor_" .. idx,
						zExtra = 0.036 + (idx - 1) * 0.0005,
					}
				end
				processPhaseChannel(cKey, exLyr.keyframes, exLyr.transforms, nil)
			end
		else
			processPhaseChannel("extra", faceData.extra_keyframes, faceData.extra_transforms, nil)
		end
	end

	-- Hide original Head.face Decal via Phase Item + Texture Property track
	if origDecal and totalKeys > 0 then
		origDecal.Transparency = 0
		local sortedF = {}
		for f in pairs(activeFrames) do table.insert(sortedF, f) end
		table.sort(sortedF)
		if #sortedF == 0 or sortedF[1] > 0 then table.insert(sortedF, 1, 0) end
		local texKeys = {}
		local lastTex = nil
		for _, f in ipairs(sortedF) do
			local tSec = f / phaseFps
			local anyOn = false
			local function isOn(track)
				local k = sampleStep(track, tSec)
				return (k ~= nil and k.roblox_texture_url ~= nil and k.roblox_texture_url ~= "")
			end
			if isFull then
				anyOn = animateOrigOnFullFace or isOn(faceData.face_keyframes)
			elseif isHybrid then
				local sw = sampleStep(faceData.layer_switch_keyframes, tSec)
				local useSplit = (sw ~= nil and (tonumber(sw.mode) or 0) >= 1)
				if useSplit then
					if hasDualSwitch then
						local dek = sampleStep(faceData.dual_eyes_keyframes, tSec)
						local isDualNow = (dek ~= nil and dek.enabled == true)
						if isDualNow then
							anyOn = isOn(faceData.left_eye_keyframes) or isOn(faceData.right_eye_keyframes) or isOn(faceData.mouth_keyframes)
						else
							anyOn = isOn(faceData.eye_keyframes) or isOn(faceData.mouth_keyframes)
						end
					else
						anyOn = isOn(faceData.eye_keyframes) or isOn(faceData.left_eye_keyframes) or isOn(faceData.right_eye_keyframes) or isOn(faceData.mouth_keyframes)
					end
				else
					anyOn = animateOrigOnFullFace or isOn(faceData.face_keyframes)
				end
			else
				if hasDualSwitch then
					local dek = sampleStep(faceData.dual_eyes_keyframes, tSec)
					local isDualNow = (dek ~= nil and dek.enabled == true)
					if isDualNow then
						anyOn = isOn(faceData.left_eye_keyframes) or isOn(faceData.right_eye_keyframes) or isOn(faceData.mouth_keyframes)
					else
						anyOn = isOn(faceData.eye_keyframes) or isOn(faceData.mouth_keyframes)
					end
				else
					anyOn = isOn(faceData.eye_keyframes) or isOn(faceData.left_eye_keyframes) or isOn(faceData.right_eye_keyframes) or isOn(faceData.mouth_keyframes)
				end
			end
			local texVal = anyOn and "" or origTex
			if texVal ~= lastTex then
				table.insert(texKeys, { frame = f, val = texVal })
				lastTex = texVal
			end
		end
		if #texKeys > 0 then
			upsertPhaseStringProp(origDecal, "Texture", texKeys)
			local origTransKeys = {}
			local lastOTr = nil
			for _, tk in ipairs(texKeys) do
				local trVal = (tk.val == "") and 1 or 0
				if trVal ~= lastOTr then
					table.insert(origTransKeys, { frame = tk.frame, val = trVal })
					lastOTr = trVal
				end
			end
			if #origTransKeys > 0 then
				upsertPhaseNumberProp(origDecal, "Transparency", 0, origTransKeys)
			end
		end
	end

	-- Phase 3: Optional Body Animation Injection into PhaseCompactV2 ("J" tracks with delta frames + slot-10 C1)
	local bodyNote = ""
	if C.includeBodyInInject and C.extractBodyPoseTracks then
		local srcBodyKfs = boundBodyKfs
		if (not srcBodyKfs or not srcBodyKfs.Parent) and rigModel then
			srcBodyKfs = resolveTargetBodyKfs(rigModel)
		end
		if srcBodyKfs and srcBodyKfs:IsA("KeyframeSequence") then
			local bTracks, bBones = C.extractBodyPoseTracks(srcBodyKfs)
			if bBones > 0 then
				local motorByPart1 = {}
				for _, desc in ipairs(rigModel:GetDescendants()) do
					if desc:IsA("Motor6D") and desc.Part1 then
						motorByPart1[desc.Part1.Name] = desc
					end
				end
				local bodyKeyTotal = 0
				for boneName, kList in pairs(bTracks) do
					local mot = motorByPart1[boneName]
					if mot then
						local jointTr = findOrCreateJointTrack(mot.Name, boneName, mot)
						if jointTr then
							local baseC1 = mot.C1
							local byFrame = {}
							local frameList = {}
							for _, k in ipairs(kList) do
								local f = math.max(0, math.floor(k.t * phaseFps + 0.5))
								if not byFrame[f] then table.insert(frameList, f) end
								byFrame[f] = k.cf
							end
							table.sort(frameList)
							-- Safe lossless deduplication: skip middle holds where CFrame is identical to both neighbors
							local function samePhaseCF(a, b)
								local a1,a2,a3,a4,a5,a6,a7,a8,a9,a10,a11,a12 = a:GetComponents()
								local b1,b2,b3,b4,b5,b6,b7,b8,b9,b10,b11,b12 = b:GetComponents()
								return math.abs(a1-b1)<1e-4 and math.abs(a2-b2)<1e-4 and math.abs(a3-b3)<1e-4
									and math.abs(a4-b4)<1e-4 and math.abs(a5-b5)<1e-4 and math.abs(a6-b6)<1e-4
									and math.abs(a7-b7)<1e-4 and math.abs(a8-b8)<1e-4 and math.abs(a9-b9)<1e-4
									and math.abs(a10-b10)<1e-4 and math.abs(a11-b11)<1e-4 and math.abs(a12-b12)<1e-4
							end
							local filteredFrames = {}
							local nF = #frameList
							for idxF = 1, nF do
								local f = frameList[idxF]
								local keep = (idxF == 1 or idxF == nF)
									or not (samePhaseCF(byFrame[frameList[idxF - 1]], byFrame[f])
										and samePhaseCF(byFrame[f], byFrame[frameList[idxF + 1]]))
								if keep then
									table.insert(filteredFrames, f)
								end
							end
							local jointKeys = {}
							local prevF = 0
							for _, f in ipairs(filteredFrames) do
								noteFrame(f)
								local cf = byFrame[f]
								local encTf = encodePhaseCFrame(cf)
								local encC1 = (encTf == "i") and false or encodePhaseCFrame(baseC1 * cf:Inverse())
								local deltaF = math.max(0, f - prevF)
								prevF = f
								table.insert(jointKeys, {
									deltaF, encTf,
									false, false, false, false, false, false, false, encC1,
									false, false, false, false, false, false,
									nextKeyId(),
								})
								bodyKeyTotal += 1
							end
							jointTr[7] = jointKeys
						end
					end
				end
				totalKeys += bodyKeyTotal
				bodyNote = string.format(" + Body(%d bones, %d KFs)", bBones, bodyKeyTotal)
			end
		end
	end

	if maxFrame > (tonumber(payload.d) or 0) then
		payload.d = maxFrame
	end
	if type(payload.pa) == "table" then
		payload.pa[1] = tonumber(payload.pa[1]) or 0
		if (tonumber(payload.pa[2]) or 0) < payload.d then
			payload.pa[2] = payload.d
		end
	else
		payload.pa = { 0, payload.d }
	end

	-- Reorder & reindex tracks so every Property ("P") track sits immediately under its parent Joint/Item/Rig
	-- and every parent index (tr[11], tr[16]) matches Phase Animator's exact native layout!
	do
		local propsByParentId = {}
		local orphanProps = {}
		local nonProps = {}
		local function getOwnerId(tr)
			local tt = tr[1]
			if tt == "R" and type(tr[5]) == "table" then return tr[5].id
			elseif tt == "J" and type(tr[13]) == "table" then return tr[13].id
			elseif tt == "I" and type(tr[7]) == "table" then return tr[7].id
			elseif tt == "F" and type(tr[6]) == "table" then return tr[6].id
			end
			return nil
		end
		local ownerExists = {}
		for _, tr in ipairs(payload.t) do
			if tr[1] ~= "P" then
				local oid = getOwnerId(tr)
				if oid then ownerExists[oid] = true end
				table.insert(nonProps, tr)
			end
		end
		for _, tr in ipairs(payload.t) do
			if tr[1] == "P" then
				local po = type(tr[15]) == "table" and tr[15].po or nil
				if po and ownerExists[po] then
					propsByParentId[po] = propsByParentId[po] or {}
					table.insert(propsByParentId[po], tr)
				else
					table.insert(orphanProps, tr)
				end
			end
		end
		local ordered = {}
		local newRigIdx = 1
		local ownerIdxById = {}
		local ownerTypeById = {}
		for _, tr in ipairs(nonProps) do
			table.insert(ordered, tr)
			local curIdx = #ordered
			if tr[1] == "R" then newRigIdx = curIdx end
			local oid = getOwnerId(tr)
			if oid then
				ownerIdxById[oid] = curIdx
				ownerTypeById[oid] = tr[1]
				local plist = propsByParentId[oid]
				if plist then
					for _, ptr in ipairs(plist) do
						table.insert(ordered, ptr)
					end
				end
			end
		end
		for _, ptr in ipairs(orphanProps) do
			table.insert(ordered, ptr)
		end
		for _, tr in ipairs(ordered) do
			if tr[1] == "J" or tr[1] == "E" then
				tr[2] = newRigIdx
			elseif tr[1] == "P" then
				local po = type(tr[15]) == "table" and tr[15].po or nil
				local pIdx = po and ownerIdxById[po] or nil
				local pType = po and ownerTypeById[po] or nil
				if pIdx then
					tr[16] = pIdx
					tr[11] = (pType == "J" or pType == "R") and newRigIdx or pIdx
				end
			end
		end
		payload.t = ordered
	end

	local saveTotalKeys = 0
	for _, tr in ipairs(payload.t) do
		if tr[1] == "J" and type(tr[7]) == "table" then
			saveTotalKeys += #tr[7]
		elseif tr[1] == "P" and type(tr[6]) == "table" then
			saveTotalKeys += #tr[6]
		end
	end

	local okEnc, encodedOrErr = pcall(function()
		return HttpService:JSONEncode(payload)
	end)
	if not okEnc then
		setStatus(string.format(L("err_phase_decode"), tostring(encodedOrErr)), C.red)
		return
	end

	-- Write using Phase Animator's native chunking (180,000 byte DataChunks) so large animations save with ZERO key loss!
	local function computePhaseDjb2(str)
		local h = 5381
		for i = 1, #str do
			h = (h * 33 + string.byte(str, i)) % 4294967296
		end
		return string.format("%08x", h)
	end

	local PHASE_CHUNK_SIZE = 180000
	local oldJournal = saveFolder:FindFirstChild("_PhaseSaveJournalV1")
	if oldJournal then oldJournal:Destroy() end
	local oldChunks = saveFolder:FindFirstChild("DataChunks")
	if oldChunks then oldChunks:Destroy() end

	local chunkCount = 1
	local okWrite, writeErr = pcall(function()
		dataVal:SetAttribute("Format", "PhaseCompactV2")
		dataVal:SetAttribute("Bytes", #encodedOrErr)
		dataVal:SetAttribute("Journaled", nil)
		dataVal:SetAttribute("PhaseAnimatorActiveRevision", nil)
		if #encodedOrErr < PHASE_CHUNK_SIZE then
			dataVal.Value = encodedOrErr
			dataVal:SetAttribute("Chunked", false)
			dataVal:SetAttribute("ChunkCount", nil)
		else
			chunkCount = math.ceil(#encodedOrErr / PHASE_CHUNK_SIZE)
			dataVal.Value = "__PHASE_ANIMATOR_CHUNKED_V2__"
			dataVal:SetAttribute("Chunked", true)
			dataVal:SetAttribute("ChunkCount", chunkCount)
			local cf = Instance.new("Folder")
			cf.Name = "DataChunks"
			cf:SetAttribute("Bytes", #encodedOrErr)
			cf.Parent = saveFolder
			for idx = 1, chunkCount do
				local st = (idx - 1) * PHASE_CHUNK_SIZE + 1
				local sv = Instance.new("StringValue")
				sv.Name = string.format("%04d", idx)
				sv.Value = string.sub(encodedOrErr, st, st + PHASE_CHUNK_SIZE - 1)
				sv:SetAttribute("Bytes", #sv.Value)
				sv.Parent = cf
			end
		end
	end)
	if not okWrite then
		setStatus(string.format(L("err_phase_decode"), tostring(writeErr)), C.red)
		return
	end
	local contentHash = computePhaseDjb2(encodedOrErr)
	dataVal:SetAttribute("ContentHash", contentHash)
	saveFolder:SetAttribute("Format", "PhaseCompactV2")
	saveFolder:SetAttribute("JournalFormat", nil)
	saveFolder:SetAttribute("PhaseAnimatorActiveRevision", nil)
	saveFolder:SetAttribute("PhaseAnimatorRevisionSequence", nil)
	saveFolder:SetAttribute("ContentHash", contentHash)
	saveFolder:SetAttribute("ChunkCount", chunkCount)
	saveFolder:SetAttribute("Bytes", #encodedOrErr)
	saveFolder:SetAttribute("DurationFrames", payload.d)
	saveFolder:SetAttribute("TrackCount", #payload.t)
	saveFolder:SetAttribute("KeyCount", saveTotalKeys)
	saveFolder:SetAttribute("PhaseRefLedgerCount", #ledger:GetChildren())
	saveFolder:SetAttribute("PhaseRefLedgerVersion", 1)

	-- Clear stale Phase autosaves matching this project's GUID so Phase opens our freshly injected save!
	local saveGuid = saveFolder:GetAttribute("PhaseAnimatorSaveGuid")
	local autosaves = ServerStorage:FindFirstChild("PhaseAnimatorAutosaves")
	if autosaves and type(saveGuid) == "string" and saveGuid ~= "" then
		for _, asv in ipairs(autosaves:GetChildren()) do
			if asv:GetAttribute("ProjectSaveGuid") == saveGuid or asv:GetAttribute("LineageSaveGuid") == saveGuid then
				pcall(function() asv:Destroy() end)
			end
		end
	end

	local rigKind = (rigModel and rigModel:FindFirstChild("UpperTorso")) and "R15" or "R6"
	local spTag = fromSavedPack and (" [Saved Pack: " .. fromSavedPack .. "]") or ""
	print(string.format("[KanirFace -> Phase] OK: %s / %s (%s) | injected=%d | totalKeys=%d | tracks=%d | bytes=%d | chunks=%d | dur=%dF | srcFps=%s -> dstFps=%d%s%s", rigModel.Name, saveFolder.Name, rigKind, totalKeys, saveTotalKeys, #payload.t, #encodedOrErr, chunkCount, payload.d, tostring(faceData.fps or "?"), phaseFps, bodyNote, spTag))
	Selection:Set({saveFolder})
	setStatus((fromSavedPack and ("[Saved Pack: " .. fromSavedPack .. "] ") or "") .. string.format(L("ok_phase_inject"), rigModel.Name, saveFolder.Name, totalKeys) .. bodyNote, C.green)
	end)
	end
	phaseUI.refreshSaves(phaseUI.getSelectedSave())
	local _sv = phaseUI.getSelectedSave()
	if not _sv or not C.fpsGuard then _doInject(); return end
	C.fpsGuard.checkAndRun("Phase", _sv.Name, C.peekSaveFps("Phase", _sv), _doInject)
end)
end

-- ============================================================================
-- STYL ANIMATOR INJECTOR (ServerStorage.StylAnimator["Rig Animations"])
-- Supports Full / Split / Hybrid / Dual Eyes / Pupils / Multi-FX 1..8
-- + Motor6D CFrame (px,py,pz,rx,ry,rz deg) + BasePart.Size + Decal.Texture/Transparency
-- + Optional Phase-3 Body Injection (R6 & R15)
-- ============================================================================
do
	local stylUI = C.stylUI
	local RAD2DEG = 180 / math.pi

	local function r5(x)
		return math.floor((x or 0) * 100000 + 0.5) / 100000
	end

	-- Lossless linear keyframe simplification: removes flat runs and collinear mid-points
	-- within tolerance `eps` so Styl's timeline stays ultra-fast with 0 visual loss.
	local function simplifyStylKeys(keys, eps, omitIfAllZero)
		local n = #keys
		if n == 0 then return nil end
		eps = eps or 1e-4
		-- Check if all values are constant
		local firstVal = keys[1][2]
		local allSame = true
		for i = 2, n do
			if math.abs(keys[i][2] - firstVal) > eps then
				allSame = false
				break
			end
		end
		if allSame then
			if omitIfAllZero and math.abs(firstVal) <= eps then
				return nil
			end
			return { keys[1] }
		end
		-- Iterative greedy linear-interpolation simplification (preserves exact corners & holds)
		local out = { keys[1] }
		local anchor = 1
		local i = 2
		while i < n do
			local a = keys[anchor]
			local c = keys[i + 1]
			local dt = c[1] - a[1]
			local okCollinear = true
			if dt > 0 then
				for j = anchor + 1, i do
					local b = keys[j]
					local alpha = (b[1] - a[1]) / dt
					local interp = a[2] + (c[2] - a[2]) * alpha
					if math.abs(b[2] - interp) > eps then
						okCollinear = false
						break
					end
				end
			end
			if okCollinear then
				i += 1
			else
				table.insert(out, keys[i])
				anchor = i
				i += 1
			end
		end
		table.insert(out, keys[n])
		return out
	end

	local function stylAssetNumber(url)
		if type(url) == "number" then return math.max(0, math.floor(url + 0.5)) end
		if type(url) ~= "string" or url == "" then return 0 end
		local id = string.match(url, "[?&]id=(%d+)")
			or string.match(url, "rbxassetid://(%d+)")
			or string.match(url, "/asset/(%d+)")
			or string.match(url, "^%s*(%d+)%s*$")
			or string.match(url, "(%d%d%d%d%d+)")
		return tonumber(id) or 0
	end

	local function stylEulerFilter(rx, ry, rz, ref)
		if not ref then return rx, ry, rz end
		local prx, pry, prz = ref[1], ref[2], ref[3]
		local function nearest(a, b)
			return a + math.floor((b - a + 180) / 360) * 360
		end
		local ax, ay, az = nearest(rx, prx), nearest(ry, pry), nearest(rz, prz)
		local bx, by, bz = nearest(180 - rx, prx), nearest(180 + ry, pry), nearest(180 + rz, prz)
		local da = math.abs(ax - prx) + math.abs(ay - pry) + math.abs(az - prz)
		local db = math.abs(bx - prx) + math.abs(by - pry) + math.abs(bz - prz)
		if db < da then
			return bx, by, bz
		end
		return ax, ay, az
	end

	local function stylDecomposeCF(cf, ref)
		local rx, ry, rz = cf:ToEulerAnglesXYZ()
		rx, ry, rz = stylEulerFilter(rx * RAD2DEG, ry * RAD2DEG, rz * RAD2DEG, ref)
		local p = cf.Position
		return p.X, p.Y, p.Z, rx, ry, rz
	end

	local function stylPathOf(inst)
		local parts = {}
		local cur = inst
		while cur and cur ~= game do
			local name = (string.gsub(cur.Name, "[/:]", "_"))
			local parent = cur.Parent
			if parent then
				local same, index = 0, 0
				for _, sib in ipairs(parent:GetChildren()) do
					if sib.Name == cur.Name then
						same += 1
						if sib == cur then index = same end
					end
				end
				if same > 1 then
					name = name .. "#" .. index
				end
			end
			table.insert(parts, 1, name)
			cur = parent
		end
		return table.concat(parts, "/")
	end

	stylUI.refreshBtn.MouseButton1Click:Connect(function()
		stylUI.refreshSaves(stylUI.getSelectedSave())
	end)

	stylUI.nextBtn.MouseButton1Click:Connect(function()
		if #stylUI.savesList == 0 then
			stylUI.refreshSaves()
		end
		if #stylUI.savesList > 0 then
			stylUI.saveIndex = (stylUI.saveIndex % #stylUI.savesList) + 1
			stylUI.refreshSaves(stylUI.savesList[stylUI.saveIndex])
		end
	end)

	stylUI.injectBtn.MouseButton1Click:Connect(function()
		local function _doInject()
		C.runSafe("StylInject", function()
			local fromSavedPack = C.activeSavedPackName
			stopPreview(true)
			stylUI.refreshSaves(stylUI.getSelectedSave())
			local saveFolder = stylUI.getSelectedSave()
			if not saveFolder then
				setStatus(L("err_styl_none"), C.amber)
				return
			end

			local faceData = loadFaceData()
			if not faceData then
				setStatus(L("err_json"), C.red)
				return
			end

			-- Read existing Data_1..Data_N JSON chunks
			local rawParts = {}
			local ci = 1
			while true do
				local dv = saveFolder:FindFirstChild("Data_" .. ci)
				if not dv or not dv:IsA("StringValue") then break end
				table.insert(rawParts, dv.Value)
				ci += 1
			end
			local okDec, doc = pcall(HttpService.JSONDecode, HttpService, table.concat(rawParts))
			if not okDec or type(doc) ~= "table" then
				setStatus(string.format(L("err_styl_decode"), tostring(doc)), C.red)
				return
			end
			if type(doc.tracks) ~= "table" then doc.tracks = {} end

			-- Resolve target Rig
			local rigModel = nil
			local rigRef = saveFolder:FindFirstChild("Rig")
			if rigRef and rigRef:IsA("ObjectValue") and rigRef.Value and rigRef.Value:IsA("Model") then
				rigModel = rigRef.Value
			end
			if not rigModel then
				local sceneFolder = saveFolder:FindFirstChild("Scene")
				local rEntry = sceneFolder and sceneFolder:FindFirstChild("rig:")
				if rEntry and rEntry:IsA("ObjectValue") and rEntry.Value and rEntry.Value:IsA("Model") then
					rigModel = rEntry.Value
				end
			end
			if not rigModel and type(doc.rig) == "string" and doc.rig ~= "" then
				local found = workspace:FindFirstChild(doc.rig, true)
				if found and found:IsA("Model") then rigModel = found end
			end
			if not rigModel then
				local _, selRig = findHeadFromSelection()
				rigModel = selRig
			end
			local head = rigModel and rigModel:FindFirstChild("Head")
			if not rigModel or not head or not head:IsA("BasePart") then
				setStatus(L("err_no_head"), C.red)
				return
			end

			local stylFps = tonumber(doc.fps) or tonumber(saveFolder:GetAttribute("Fps")) or 60
			if stylFps <= 0 then stylFps = 60 end
			doc.fps = stylFps

			-- Ensure Scene folder & primary rig manifest entry exist
			local sceneFolder = saveFolder:FindFirstChild("Scene")
			if not sceneFolder or not sceneFolder:IsA("Folder") then
				sceneFolder = Instance.new("Folder")
				sceneFolder.Name = "Scene"
				sceneFolder.Parent = saveFolder
			end
			do
				local rObj = sceneFolder:FindFirstChild("rig:")
				if not rObj or not rObj:IsA("ObjectValue") then
					rObj = Instance.new("ObjectValue")
					rObj.Name = "rig:"
					rObj.Parent = sceneFolder
				end
				rObj.Value = rigModel
				rObj:SetAttribute("Kind", "rig")
				rObj:SetAttribute("Prefix", "")
				rObj:SetAttribute("Primary", true)
			end

			local function ensureStylProp(inst, propName)
				local id = stylPathOf(inst) .. "::" .. propName
				local keyName = string.sub("prop:" .. id, 1, 100)
				local ref = sceneFolder:FindFirstChild(keyName)
				if not ref or not ref:IsA("ObjectValue") then
					ref = Instance.new("ObjectValue")
					ref.Name = keyName
					ref.Parent = sceneFolder
				end
				ref.Value = inst
				ref:SetAttribute("Kind", "prop")
				ref:SetAttribute("Prop", propName)
				ref:SetAttribute("Id", id)
				ref:SetAttribute("Label", propName)
				ref:SetAttribute("Primary", false)
				return id
			end

			local maxFrame = tonumber(doc.length) or 120
			local function noteFrame(f)
				if f > maxFrame then maxFrame = f end
			end

			local origDecal = findOriginalFaceDecal(head)
			local origTex = head:GetAttribute("FaceAnim_OrigTexture")
			if origTex == nil or origTex == "" then
				origTex = (origDecal and origDecal.Texture) or ""
				if origTex ~= "" then head:SetAttribute("FaceAnim_OrigTexture", origTex) end
			end

			local isHybrid = (faceData.mode == "HYBRID")
			local isFull = (faceData.mode == "FULL")
			local isDualEyes = (faceData.dual_eyes == true)
			local isPupilMode = (faceData.mode == "PUPIL" or faceData.pupil_enabled == true)
			local hasDualSwitch = (type(faceData.dual_eyes_keyframes) == "table" and #faceData.dual_eyes_keyframes > 0)
			local hasPupilSwitch = (type(faceData.pupil_enabled_keyframes) == "table" and #faceData.pupil_enabled_keyframes > 0)
			local hasExtraSwitch = (type(faceData.extra_enabled_keyframes) == "table" and #faceData.extra_enabled_keyframes > 0)
			local lim = (faceData.limit_enabled == true)
			local srcFps = tonumber(faceData.fps) or 24
			local durationSec = tonumber(faceData.duration_sec) or 0
			if durationSec > 0 then
				noteFrame(math.ceil(durationSec * stylFps))
			end

			local function trackHasMove(tfList)
				if type(tfList) ~= "table" or #tfList == 0 then return false end
				for _, tf in ipairs(tfList) do
					if math.abs(tf.x or 0) > 1e-4 or math.abs(tf.y or 0) > 1e-4
						or math.abs((tf.sx or 1) - 1) > 1e-4 or math.abs((tf.sy or 1) - 1) > 1e-4
						or math.abs(tf.rot or 0) > 1e-4 then
						return true
					end
				end
				return false
			end

			local function injectStylJointAndScale(partName, motorName, fp, mot, tfList)
				if not fp or not mot or type(tfList) ~= "table" or #tfList == 0 then return 0 end
				local hasScale = false
				for _, tf in ipairs(tfList) do
					if math.abs((tf.sx or 1) - 1) > 1e-4 or math.abs((tf.sy or 1) - 1) > 1e-4 then
						hasScale = true
						break
					end
				end
				local sorted = {}
				for _, tf in ipairs(tfList) do table.insert(sorted, tf) end
				table.sort(sorted, function(a, b) return (tonumber(a.time_sec) or 0) < (tonumber(b.time_sec) or 0) end)

				local denseFrames = {}
				local seenF = {}
				local function addSample(tSec)
					local f = math.max(0, math.floor(tSec * stylFps + 0.5))
					if not seenF[f] then
						seenF[f] = true
						table.insert(denseFrames, { frame = f, t = f / stylFps })
					end
				end
				addSample(0)
				for _, tf in ipairs(sorted) do
					addSample(tonumber(tf.time_sec) or 0)
				end
				local stepSec = 1 / math.max(1, srcFps)
				for i = 1, #sorted - 1 do
					local a, b = sorted[i], sorted[i + 1]
					local ta, tb = tonumber(a.time_sec) or 0, tonumber(b.time_sec) or 0
					local changed = math.abs((a.x or 0) - (b.x or 0)) > 1e-4
						or math.abs((a.y or 0) - (b.y or 0)) > 1e-4
						or math.abs((a.sx or 1) - (b.sx or 1)) > 1e-4
						or math.abs((a.sy or 1) - (b.sy or 1)) > 1e-4
						or math.abs((a.rot or 0) - (b.rot or 0)) > 1e-4
					if changed and tb > ta + 1e-4 then
						local t = ta + stepSec
						while t < tb - 1e-4 do
							addSample(t)
							t += stepSec
						end
					end
				end
				table.sort(denseFrames, function(a, b) return a.frame < b.frame end)

				local pxK, pyK, pzK, rxK, ryK, rzK = {}, {}, {}, {}, {}, {}
				local sxK, syK, szK = {}, {}, {}
				local prevEuler = nil
				local baseW, baseH = head.Size.X, head.Size.Y
				local baseZ = fp.Size.Z

				for _, smp in ipairs(denseFrames) do
					local f = smp.frame
					noteFrame(f)
					local x, y, sx, sy, rot = sampleTransform(sorted, smp.t)
					local offsetCF = computeOrbitCFrame(head, x, y, lim, rot)
					local px, py, pz, rx, ry, rz = stylDecomposeCF(offsetCF, prevEuler)
					prevEuler = { rx, ry, rz }
					table.insert(pxK, { f, r5(px), "l", "io", "C" })
					table.insert(pyK, { f, r5(py), "l", "io", "C" })
					table.insert(pzK, { f, r5(pz), "l", "io", "C" })
					table.insert(rxK, { f, r5(rx), "l", "io", "C" })
					table.insert(ryK, { f, r5(ry), "l", "io", "C" })
					table.insert(rzK, { f, r5(rz), "l", "io", "C" })
					if hasScale then
						local w = math.max(0.05, baseW * math.abs(sx or 1))
						local h = math.max(0.05, baseH * math.abs(sy or 1))
						table.insert(sxK, { f, r5(w), "l", "io", "C" })
						table.insert(syK, { f, r5(h), "l", "io", "C" })
						table.insert(szK, { f, r5(baseZ), "l", "io", "C" })
					end
				end

				local trOut = {}
				local spx = simplifyStylKeys(pxK, 1e-4, true)
				local spy = simplifyStylKeys(pyK, 1e-4, true)
				local spz = simplifyStylKeys(pzK, 1e-4, true)
				local srx = simplifyStylKeys(rxK, 1e-3, true)
				local sry = simplifyStylKeys(ryK, 1e-3, true)
				local srz = simplifyStylKeys(rzK, 1e-3, true)
				if spx then trOut.px = spx end
				if spy then trOut.py = spy end
				if spz then trOut.pz = spz end
				if srx then trOut.rx = srx end
				if sry then trOut.ry = sry end
				if srz then trOut.rz = srz end
				local keptCount = 0
				if next(trOut) then
					doc.tracks[partName] = trOut
					for _, arr in pairs(trOut) do keptCount += #arr end
				end
				if hasScale and #sxK > 0 then
					local ssx = simplifyStylKeys(sxK, 1e-4, false)
					local ssy = simplifyStylKeys(syK, 1e-4, false)
					local ssz = simplifyStylKeys(szK, 1e-4, false)
					local sizeTr = {}
					if ssx then sizeTr.x = ssx; keptCount += #ssx end
					if ssy then sizeTr.y = ssy; keptCount += #ssy end
					if ssz then sizeTr.z = ssz; keptCount += #ssz end
					if next(sizeTr) then
						local sizeId = ensureStylProp(fp, "Size")
						doc.tracks[sizeId] = sizeTr
					end
				end
				return keptCount
			end

			local totalKeys = 0
			local activeFrames = {}
			local CH_MAP = {
				face = { decal = "RBXFullFaceDecal", part = "RBXFullFacePart", motor = "FullFaceMotor", zExtra = 0.015 },
				eye = { decal = "RBXEyeDecal", part = "RBXEyePart", motor = "EyeMotor", zExtra = 0.018 },
				left_eye = { decal = "RBXLeftEyeDecal", part = "RBXLeftEyePart", motor = "LeftEyeMotor", zExtra = 0.019 },
				right_eye = { decal = "RBXRightEyeDecal", part = "RBXRightEyePart", motor = "RightEyeMotor", zExtra = 0.020 },
				pupil = { decal = "RBXPupilDecal", part = "RBXPupilPart", motor = "PupilMotor", zExtra = 0.032 },
				left_pupil = { decal = "RBXLeftPupilDecal", part = "RBXLeftPupilPart", motor = "LeftPupilMotor", zExtra = 0.0324 },
				right_pupil = { decal = "RBXRightPupilDecal", part = "RBXRightPupilPart", motor = "RightPupilMotor", zExtra = 0.0328 },
				mouth = { decal = "RBXMouthDecal", part = "RBXMouthPart", motor = "MouthMotor", zExtra = 0.022 },
				extra = { decal = "RBXExtraDecal", part = "RBXExtraPart", motor = "ExtraMotor", zExtra = 0.036 },
			}

			local faceHasMove = trackHasMove(faceData.face_transforms)
			local animateOrigOnFullFace = faceHasMove and (origTex ~= "")

			local function processStylChannel(chKey, kfList, tfList, hybridRole)
				local hasKfList = (type(kfList) == "table" and #kfList > 0)
				local hasMove = trackHasMove(tfList)
				if not hasKfList and not (chKey == "face" and animateOrigOnFullFace) then return end
				local info = CH_MAP[chKey]
				local targetObj = nil
				local targetProp = "Texture"
				if hasMove or not isPluginCleanDecalMode(head) then
					head:SetAttribute("FaceAnim_SetupMode", "MOTOR6D")
					local fp, mot, dec = ensurePluginMotorDecalLayer(head, info.part, info.motor, info.zExtra)
					local sg = fp and fp:FindFirstChild("FaceLayerGui")
					local img = sg and sg:FindFirstChild("Img")
					if sg and img and img:IsA("ImageLabel") then
						sg.Enabled = true
						if dec then dec.Texture = ""; dec.Transparency = 1 end
						targetObj = img
						targetProp = "Image"
					else
						targetObj = dec
						targetProp = "Texture"
					end
					if hasMove then
						totalKeys += injectStylJointAndScale(info.part, info.motor, fp, mot, tfList)
					end
				else
					targetObj = ensurePluginCleanDecalLayer(head, info.decal, chKey == "face" and 2 or (chKey == "mouth" and 4 or 3))
				end
				if not targetObj then return end

				local propKeys = {}
				local isPupilCh = (chKey == "pupil" or chKey == "left_pupil" or chKey == "right_pupil")
				local isExtraCh = (chKey == "extra" or chKey:sub(1, 6) == "extra_")
				local useSwitchGate = (hybridRole and type(faceData.layer_switch_keyframes) == "table" and #faceData.layer_switch_keyframes > 0)
				local useDualGate = hasDualSwitch and (chKey == "eye" or chKey == "left_eye" or chKey == "right_eye")
				local usePupilGate = isPupilCh and (hasPupilSwitch or isHybrid)
				local useExtraGate = isExtraCh and hasExtraSwitch

				if useSwitchGate or useDualGate or usePupilGate or useExtraGate then
					local fSet = { [0] = true }
					if hasKfList then
						for _, kf in ipairs(kfList) do
							fSet[math.max(0, math.floor((tonumber(kf.time_sec) or 0) * stylFps + 0.5))] = true
						end
					end
					if useSwitchGate or (isPupilCh and isHybrid) then
						for _, skf in ipairs(faceData.layer_switch_keyframes or {}) do
							fSet[math.max(0, math.floor((tonumber(skf.time_sec) or 0) * stylFps + 0.5))] = true
						end
					end
					if useDualGate then
						for _, dkf in ipairs(faceData.dual_eyes_keyframes) do
							fSet[math.max(0, math.floor((tonumber(dkf.time_sec) or 0) * stylFps + 0.5))] = true
						end
					end
					if usePupilGate and hasPupilSwitch then
						for _, pkf in ipairs(faceData.pupil_enabled_keyframes) do
							fSet[math.max(0, math.floor((tonumber(pkf.time_sec) or 0) * stylFps + 0.5))] = true
						end
					end
					if useExtraGate then
						for _, xkf in ipairs(faceData.extra_enabled_keyframes) do
							fSet[math.max(0, math.floor((tonumber(xkf.time_sec) or 0) * stylFps + 0.5))] = true
						end
					end
					local sortedF = {}
					for f in pairs(fSet) do table.insert(sortedF, f) end
					table.sort(sortedF)
					local lastVal = nil
					for _, f in ipairs(sortedF) do
						local tSec = f / stylFps
						local visible = true
						if useSwitchGate then
							local sw = sampleStep(faceData.layer_switch_keyframes, tSec)
							local useSplit = (sw ~= nil and (tonumber(sw.mode) or 0) >= 1)
							visible = (hybridRole == "SPLIT" and useSplit) or (hybridRole == "FULL" and not useSplit)
						end
						if visible and useDualGate then
							local dek = sampleStep(faceData.dual_eyes_keyframes, tSec)
							local isDualNow = (dek ~= nil and dek.enabled == true)
							if chKey == "eye" then visible = not isDualNow else visible = isDualNow end
						end
						if visible and isPupilCh then
							if isHybrid and type(faceData.layer_switch_keyframes) == "table" and #faceData.layer_switch_keyframes > 0 then
								local sw = sampleStep(faceData.layer_switch_keyframes, tSec)
								if (tonumber(sw and sw.mode) or 0) < 2 then visible = false end
							end
							if visible and hasPupilSwitch then
								local pek = sampleStep(faceData.pupil_enabled_keyframes, tSec)
								if not (pek and pek.enabled == true) then visible = false end
							end
							if visible and hasDualSwitch then
								local dek = sampleStep(faceData.dual_eyes_keyframes, tSec)
								local isDualNow = (dek ~= nil and dek.enabled == true)
								if chKey == "pupil" then visible = not isDualNow else visible = isDualNow end
							end
						end
						if visible and useExtraGate then
							local xek = sampleStep(faceData.extra_enabled_keyframes, tSec)
							if not (xek and xek.enabled == true) then visible = false end
						end
						local url = ""
						if visible then
							local k = hasKfList and sampleStep(kfList, tSec) or nil
							url = (k and k.roblox_texture_url) or ""
							if url == "" and chKey == "face" and animateOrigOnFullFace then
								url = origTex
							end
						end
						if url ~= lastVal then
							table.insert(propKeys, { frame = f, val = url })
							activeFrames[f] = true
							noteFrame(f)
							lastVal = url
						end
					end
				else
					local seen = {}
					if hasKfList then
						for _, kf in ipairs(kfList) do
							local f = math.max(0, math.floor((tonumber(kf.time_sec) or 0) * stylFps + 0.5))
							local url = kf.roblox_texture_url or ""
							if url == "" and chKey == "face" and animateOrigOnFullFace then url = origTex end
							if not seen[f] then
								seen[f] = true
								table.insert(propKeys, { frame = f, val = url })
								activeFrames[f] = true
								noteFrame(f)
							end
						end
					end
					table.sort(propKeys, function(a, b) return a.frame < b.frame end)
					local initUrl = (chKey == "face" and animateOrigOnFullFace) and origTex or ""
					if #propKeys == 0 or propKeys[1].frame > 0 then
						table.insert(propKeys, 1, { frame = 0, val = initUrl })
						activeFrames[0] = true
					end
				end

				if #propKeys > 0 then
					local texKeys = {}
					local lastTexNum = nil
					local transKeys = {}
					local lastTr = nil
					for _, pk in ipairs(propKeys) do
						local num = stylAssetNumber(pk.val)
						if num > 0 and num ~= lastTexNum then
							table.insert(texKeys, { pk.frame, num, "c", "io", "C" })
							lastTexNum = num
						end
						local trVal = (num > 0) and 0 or 1
						if trVal ~= lastTr then
							table.insert(transKeys, { pk.frame, trVal, "c", "io", "C" })
							lastTr = trVal
						end
					end
					if #texKeys > 0 then
						local texId = ensureStylProp(targetObj, targetProp)
						doc.tracks[texId] = { v = texKeys }
					end
					if #transKeys > 0 then
						local transProp = (targetProp == "Image") and "ImageTransparency" or "Transparency"
						local trId = ensureStylProp(targetObj, transProp)
						doc.tracks[trId] = { v = transKeys }
					end
					totalKeys += #propKeys
				end
			end

			local function combineEyePupilTransforms(eyeTfs, pupilTfs)
				if type(eyeTfs) ~= "table" or #eyeTfs == 0 then return pupilTfs end
				if type(pupilTfs) ~= "table" or #pupilTfs == 0 then return eyeTfs end
				local tSet = {}
				for _, k in ipairs(eyeTfs) do tSet[tonumber(k.time_sec) or 0] = true end
				for _, k in ipairs(pupilTfs) do tSet[tonumber(k.time_sec) or 0] = true end
				local times = {}
				for ts in pairs(tSet) do table.insert(times, ts) end
				table.sort(times)
				local out = {}
				for _, ts in ipairs(times) do
					local ex, ey, esx, esy, erot = sampleTransform(eyeTfs, ts)
					local px, py, psx, psy, prot = sampleTransform(pupilTfs, ts)
					table.insert(out, {
						time_sec = ts,
						x = ex + px, y = ey + py,
						sx = esx * psx, sy = esy * psy,
						rot = erot + prot,
					})
				end
				return out
			end

			if isFull then
				processStylChannel("face", faceData.face_keyframes, faceData.face_transforms, nil)
			elseif isHybrid then
				processStylChannel("face", faceData.face_keyframes, faceData.face_transforms, "FULL")
				if hasDualSwitch then
					processStylChannel("eye", faceData.eye_keyframes, faceData.eye_transforms, "SPLIT")
					processStylChannel("left_eye", faceData.left_eye_keyframes, faceData.left_eye_transforms, "SPLIT")
					processStylChannel("right_eye", faceData.right_eye_keyframes, faceData.right_eye_transforms, "SPLIT")
				elseif isDualEyes then
					processStylChannel("left_eye", faceData.left_eye_keyframes, faceData.left_eye_transforms, "SPLIT")
					processStylChannel("right_eye", faceData.right_eye_keyframes, faceData.right_eye_transforms, "SPLIT")
				else
					processStylChannel("eye", faceData.eye_keyframes, faceData.eye_transforms, "SPLIT")
				end
				if faceData.pupil_enabled or hasPupilSwitch then
					processStylChannel("pupil", faceData.pupil_keyframes, combineEyePupilTransforms(faceData.eye_transforms, faceData.pupil_transforms), "SPLIT")
					processStylChannel("left_pupil", faceData.left_pupil_keyframes, combineEyePupilTransforms(faceData.eye_transforms, faceData.left_pupil_transforms), "SPLIT")
					processStylChannel("right_pupil", faceData.right_pupil_keyframes, combineEyePupilTransforms(faceData.eye_transforms, faceData.right_pupil_transforms), "SPLIT")
				end
				processStylChannel("mouth", faceData.mouth_keyframes, faceData.mouth_transforms, "SPLIT")
			else
				if hasDualSwitch then
					processStylChannel("eye", faceData.eye_keyframes, faceData.eye_transforms, nil)
					processStylChannel("left_eye", faceData.left_eye_keyframes, faceData.left_eye_transforms, nil)
					processStylChannel("right_eye", faceData.right_eye_keyframes, faceData.right_eye_transforms, nil)
				elseif isDualEyes then
					processStylChannel("left_eye", faceData.left_eye_keyframes, faceData.left_eye_transforms, nil)
					processStylChannel("right_eye", faceData.right_eye_keyframes, faceData.right_eye_transforms, nil)
				else
					processStylChannel("eye", faceData.eye_keyframes, faceData.eye_transforms, nil)
				end
				if isPupilMode or faceData.pupil_enabled or hasPupilSwitch then
					processStylChannel("pupil", faceData.pupil_keyframes, combineEyePupilTransforms(faceData.eye_transforms, faceData.pupil_transforms), nil)
					processStylChannel("left_pupil", faceData.left_pupil_keyframes, combineEyePupilTransforms(faceData.eye_transforms, faceData.left_pupil_transforms), nil)
					processStylChannel("right_pupil", faceData.right_pupil_keyframes, combineEyePupilTransforms(faceData.eye_transforms, faceData.right_pupil_transforms), nil)
				end
				processStylChannel("mouth", faceData.mouth_keyframes, faceData.mouth_transforms, nil)
			end
			if faceData.extra_enabled or hasExtraSwitch then
				if type(faceData.extra_layers) == "table" and #faceData.extra_layers > 0 then
					for _, exLyr in ipairs(faceData.extra_layers) do
						local idx = tonumber(exLyr.index) or 1
						local cKey = (idx == 1) and "extra" or ("extra_" .. idx)
						if not CH_MAP[cKey] then
							CH_MAP[cKey] = {
								decal = "RBXExtraDecal_" .. idx,
								part = "RBXExtraPart_" .. idx,
								motor = "ExtraMotor_" .. idx,
								zExtra = 0.036 + (idx - 1) * 0.002,
							}
						end
						processStylChannel(cKey, exLyr.keyframes, exLyr.transforms, nil)
					end
				else
					processStylChannel("extra", faceData.extra_keyframes, faceData.extra_transforms, nil)
				end
			end

			-- Hide original Head.face Decal via Styl Prop Transparency track
			if origDecal and totalKeys > 0 then
				origDecal.Transparency = 0
				local sortedF = {}
				for f in pairs(activeFrames) do table.insert(sortedF, f) end
				table.sort(sortedF)
				if #sortedF == 0 or sortedF[1] > 0 then table.insert(sortedF, 1, 0) end
				local origTransKeys = {}
				local lastOTr = nil
				for _, f in ipairs(sortedF) do
					local tSec = f / stylFps
					local anyOn = false
					local function isOn(track)
						local k = sampleStep(track, tSec)
						return (k ~= nil and k.roblox_texture_url ~= nil and k.roblox_texture_url ~= "")
					end
					if isFull then
						anyOn = animateOrigOnFullFace or isOn(faceData.face_keyframes)
					elseif isHybrid then
						local sw = sampleStep(faceData.layer_switch_keyframes, tSec)
						local useSplit = (sw ~= nil and (tonumber(sw.mode) or 0) >= 1)
						if useSplit then
							if hasDualSwitch then
								local dek = sampleStep(faceData.dual_eyes_keyframes, tSec)
								if dek and dek.enabled == true then
									anyOn = isOn(faceData.left_eye_keyframes) or isOn(faceData.right_eye_keyframes) or isOn(faceData.mouth_keyframes)
								else
									anyOn = isOn(faceData.eye_keyframes) or isOn(faceData.mouth_keyframes)
								end
							else
								anyOn = isOn(faceData.eye_keyframes) or isOn(faceData.left_eye_keyframes) or isOn(faceData.right_eye_keyframes) or isOn(faceData.mouth_keyframes)
							end
						else
							anyOn = animateOrigOnFullFace or isOn(faceData.face_keyframes)
						end
					else
						if hasDualSwitch then
							local dek = sampleStep(faceData.dual_eyes_keyframes, tSec)
							if dek and dek.enabled == true then
								anyOn = isOn(faceData.left_eye_keyframes) or isOn(faceData.right_eye_keyframes) or isOn(faceData.mouth_keyframes)
							else
								anyOn = isOn(faceData.eye_keyframes) or isOn(faceData.mouth_keyframes)
							end
						else
							anyOn = isOn(faceData.eye_keyframes) or isOn(faceData.left_eye_keyframes) or isOn(faceData.right_eye_keyframes) or isOn(faceData.mouth_keyframes)
						end
					end
					local trVal = anyOn and 1 or 0
					if trVal ~= lastOTr then
						table.insert(origTransKeys, { f, trVal, "c", "io", "C" })
						lastOTr = trVal
					end
				end
				if #origTransKeys > 0 then
					local origTrId = ensureStylProp(origDecal, "Transparency")
					doc.tracks[origTrId] = { v = origTransKeys }
				end
			end

			-- Phase 3: Optional Body Animation Injection into Styl Doc.tracks (R6 & R15)
			local bodyNote = ""
			if C.includeBodyInInject and C.extractBodyPoseTracks then
				local srcBodyKfs = boundBodyKfs
				if (not srcBodyKfs or not srcBodyKfs.Parent) and rigModel then
					srcBodyKfs = resolveTargetBodyKfs(rigModel)
				end
				if srcBodyKfs and srcBodyKfs:IsA("KeyframeSequence") then
					local bTracks, bBones = C.extractBodyPoseTracks(srcBodyKfs)
					if bBones > 0 then
						local motorByPart1 = {}
						for _, desc in ipairs(rigModel:GetDescendants()) do
							if desc:IsA("Motor6D") and desc.Part1 then
								motorByPart1[desc.Part1.Name] = desc
							end
						end
						local bodyKeyTotal = 0
						local injectedBones = 0
						for boneName, kList in pairs(bTracks) do
							if motorByPart1[boneName] then
								local byFrame = {}
								local frameList = {}
								for _, k in ipairs(kList) do
									local f = math.max(0, math.floor(k.t * stylFps + 0.5))
									if not byFrame[f] then table.insert(frameList, f) end
									byFrame[f] = k.cf
								end
								table.sort(frameList)
								local pxK, pyK, pzK, rxK, ryK, rzK = {}, {}, {}, {}, {}, {}
								local prevEuler = nil
								for _, f in ipairs(frameList) do
									noteFrame(f)
									local px, py, pz, rx, ry, rz = stylDecomposeCF(byFrame[f], prevEuler)
									prevEuler = { rx, ry, rz }
									table.insert(pxK, { f, r5(px), "l", "io", "C" })
									table.insert(pyK, { f, r5(py), "l", "io", "C" })
									table.insert(pzK, { f, r5(pz), "l", "io", "C" })
									table.insert(rxK, { f, r5(rx), "l", "io", "C" })
									table.insert(ryK, { f, r5(ry), "l", "io", "C" })
									table.insert(rzK, { f, r5(rz), "l", "io", "C" })
									bodyKeyTotal += 1
								end
								local bTr = {}
								local spx = simplifyStylKeys(pxK, 1e-4, true)
								local spy = simplifyStylKeys(pyK, 1e-4, true)
								local spz = simplifyStylKeys(pzK, 1e-4, true)
								local srx = simplifyStylKeys(rxK, 1e-3, true)
								local sry = simplifyStylKeys(ryK, 1e-3, true)
								local srz = simplifyStylKeys(rzK, 1e-3, true)
								if spx then bTr.px = spx end
								if spy then bTr.py = spy end
								if spz then bTr.pz = spz end
								if srx then bTr.rx = srx end
								if sry then bTr.ry = sry end
								if srz then bTr.rz = srz end
								if next(bTr) then
									doc.tracks[boneName] = bTr
									injectedBones += 1
								end
							end
						end
						totalKeys += bodyKeyTotal
						bodyNote = string.format(" + Body(%d bones, %d KFs)", injectedBones, bodyKeyTotal)
					end
				end
			end

			doc.length = math.max(tonumber(doc.length) or 120, maxFrame)
			doc.rig = rigModel.Name
			doc.name = saveFolder.Name
			doc.v = doc.v or 1

			local okEnc, encodedOrErr = pcall(HttpService.JSONEncode, HttpService, doc)
			if not okEnc then
				setStatus(string.format(L("err_styl_decode"), tostring(encodedOrErr)), C.red)
				return
			end

			-- Write Data_1..Data_N chunks (180,000 bytes each, matching Styl Projects.lua CHUNK)
			local STYL_CHUNK = 180000
			local chunkCount = math.max(1, math.ceil(#encodedOrErr / STYL_CHUNK))
			for idx = 1, chunkCount do
				local st = (idx - 1) * STYL_CHUNK + 1
				local piece = string.sub(encodedOrErr, st, st + STYL_CHUNK - 1)
				local dv = saveFolder:FindFirstChild("Data_" .. idx)
				if not dv or not dv:IsA("StringValue") then
					if dv then dv:Destroy() end
					dv = Instance.new("StringValue")
					dv.Name = "Data_" .. idx
					dv.Parent = saveFolder
				end
				dv.Value = piece
			end
			local extraIdx = chunkCount + 1
			while true do
				local oldDv = saveFolder:FindFirstChild("Data_" .. extraIdx)
				if not oldDv then break end
				oldDv:Destroy()
				extraIdx += 1
			end

			-- Update Rig ObjectValue & Folder attributes
			if not rigRef or not rigRef:IsA("ObjectValue") then
				rigRef = Instance.new("ObjectValue")
				rigRef.Name = "Rig"
				rigRef.Parent = saveFolder
			end
			rigRef.Value = rigModel
			saveFolder:SetAttribute("RigName", rigModel.Name)
			saveFolder:SetAttribute("Fps", stylFps)
			saveFolder:SetAttribute("Length", doc.length)
			saveFolder:SetAttribute("Updated", os.time())

			-- Clear stale Collab Live cache so Styl loads fresh Data_1..N cleanly
			local oldLive = saveFolder:FindFirstChild("Live")
			if oldLive then
				pcall(function() oldLive:Destroy() end)
			end

			local trackCount = 0
			for _ in pairs(doc.tracks) do trackCount += 1 end
			local rigKind = (rigModel and rigModel:FindFirstChild("UpperTorso")) and "R15" or "R6"
			local spTag = fromSavedPack and (" [Saved Pack: " .. fromSavedPack .. "]") or ""
			print(string.format("[KanirFace -> Styl] OK: %s / %s (%s) | injected=%d | tracks=%d | bytes=%d | chunks=%d | dur=%dF | srcFps=%s -> dstFps=%d%s%s", rigModel.Name, saveFolder.Name, rigKind, totalKeys, trackCount, #encodedOrErr, chunkCount, doc.length, tostring(faceData.fps or "?"), stylFps, bodyNote, spTag))
			Selection:Set({saveFolder})
			setStatus((fromSavedPack and ("[Saved Pack: " .. fromSavedPack .. "] ") or "") .. string.format(L("ok_styl_inject"), rigModel.Name, saveFolder.Name, totalKeys) .. bodyNote, C.green)
		end)
		end
		stylUI.refreshSaves(stylUI.getSelectedSave())
		local _sv = stylUI.getSelectedSave()
		if not _sv or not C.fpsGuard then _doInject(); return end
		C.fpsGuard.checkAndRun("Styl", _sv.Name, C.peekSaveFps("Styl", _sv), _doInject)
	end)
end

moonRefreshBtn.MouseButton1Click:Connect(function()
	refreshMoonSaves(getSelectedMoonSave())
end)

moonNextBtn.MouseButton1Click:Connect(function()
	if #moonSavesList == 0 then
		refreshMoonSaves()
	end
	if #moonSavesList > 0 then
		moonSaveIndex = (moonSaveIndex % #moonSavesList) + 1
		refreshMoonSaves(moonSavesList[moonSaveIndex])
	end
end)

local function createEmptyMoonSave(rigModel)
	-- IMPORTANT: Never create MoonAnimator2Saves before Moon Animator 2 creates its own folder,
	-- because Moon Animator 2 caches its own folder instance reference!
	local folder = getActiveMoonSavesFolder()
	if not folder then
		return nil
	end
	local baseName = (rigModel and rigModel.Name or "FaceScene") .. "_Moon_" .. tostring(os.time() % 10000)
	local sv = Instance.new("StringValue")
	sv.Name = baseName
	local doc = {
		Information = {
			Created = os.time(),
			Modified = os.time(),
			ExportPriority = "Action",
			Length = 300,
			Looped = false,
		},
		Items = {},
	}
	if rigModel and rigModel:IsA("Model") then
		local idx = findOrAddMoonItem(doc, rigModel, "Rig")
		local f = Instance.new("Folder")
		f.Name = tostring(idx)
		f.Parent = sv
		local rf = Instance.new("Folder")
		rf.Name = "Rig"
		rf.Parent = f
	end
	sv.Value = HttpService:JSONEncode(doc)
	sv.Parent = folder
	refreshMoonSaves(sv)
	return sv
end

moonNewBtn.MouseButton1Click:Connect(function()
	local _, rigModel = findHeadFromSelection()
	local sv = createEmptyMoonSave(rigModel)
	if not sv then
		setStatus(L("err_moon_none"), C.amber)
		return
	end
	Selection:Set({sv})
	setStatus(string.format(L("ok_moon_new"), sv.Name), C.green)
end)

moonInjectBtn.MouseButton1Click:Connect(function()
	local function _doInject()
	C.runSafe("MoonInject", function()
	local fromSavedPack = C.activeSavedPackName
	stopPreview(true)

	local data = loadFaceData()
	if not data then
		setStatus(L("err_json"), C.red)
		return
	end

	-- Prefer any Moon save selected directly in Explorer, else active list item, else create inside Moon's own folder
	local preferred = getSelectedMoonSave()
	for _, obj in ipairs(Selection:Get()) do
		if obj:IsA("StringValue") and obj.Parent and obj.Parent.Name == "MoonAnimator2Saves" then
			preferred = obj
			break
		end
	end
	refreshMoonSaves(preferred)
	local saveVal = getSelectedMoonSave()

	-- Resolve Rig from Moon save's Rig item first, fallback to Explorer selection
	local rigModel = nil
	if saveVal then
		local peekDoc = decodeOrInitMoonDoc(saveVal)
		for _, item in ipairs(peekDoc.Items or {}) do
			if type(item) == "table" and type(item.Path) == "table" and item.Path.ItemType == "Rig" then
				local names = item.Path.InstanceNames or {}
				if #names >= 3 then
					local cur = game
					for ni = 2, #names do
						cur = cur and cur:FindFirstChild(names[ni]) or nil
					end
					if cur and cur:IsA("Model") then
						rigModel = cur
						break
					end
				end
			end
		end
	end
	if not rigModel then
		local _, selRig = findHeadFromSelection()
		rigModel = selRig
	end
	local head = rigModel and rigModel:FindFirstChild("Head")
	if not rigModel or not head or not head:IsA("BasePart") then
		setStatus(L("err_no_head"), C.red)
		return
	end

	if not saveVal then
		saveVal = createEmptyMoonSave(rigModel)
		if not saveVal then
			setStatus(L("err_moon_none"), C.amber)
			return
		end
	end

	-- Ensure face setup exists WITHOUT wiping existing Motor6D parts
	if head:GetAttribute("FaceAnim_SetupMode") == "MOTOR6D" or head:FindFirstChild("FullFaceMotor") or head:FindFirstChild("EyeMotor") or not isPluginCleanDecalMode(head) then
		head:SetAttribute("FaceAnim_SetupMode", "MOTOR6D")
		ensurePluginMotorDecalLayer(head, "RBXFullFacePart", "FullFaceMotor", 0.015)
		ensurePluginMotorDecalLayer(head, "RBXEyePart", "EyeMotor", 0.018)
		ensurePluginMotorDecalLayer(head, "RBXLeftEyePart", "LeftEyeMotor", 0.019)
		ensurePluginMotorDecalLayer(head, "RBXRightEyePart", "RightEyeMotor", 0.020)
		ensurePluginMotorDecalLayer(head, "RBXPupilPart", "PupilMotor", 0.032)
		ensurePluginMotorDecalLayer(head, "RBXLeftPupilPart", "LeftPupilMotor", 0.0324)
		ensurePluginMotorDecalLayer(head, "RBXRightPupilPart", "RightPupilMotor", 0.0328)
		ensurePluginMotorDecalLayer(head, "RBXMouthPart", "MouthMotor", 0.022)
		ensurePluginMotorDecalLayer(head, "RBXExtraPart", "ExtraMotor", 0.036)
	end
	if ensurePluginExtraLayersFromData then
		ensurePluginExtraLayersFromData(head, data)
	end

	local doc = decodeOrInitMoonDoc(saveVal)
	local moonFps = tonumber(doc.Information and doc.Information.FPS) or MOON_FPS
	if moonFps <= 0 then moonFps = 60 end
	doc.Information.FPS = moonFps

	local rigItemIdx = findOrAddMoonItem(doc, rigModel, "Rig")
	local rigItemFolder = saveVal:FindFirstChild(tostring(rigItemIdx))
	if not rigItemFolder then
		rigItemFolder = Instance.new("Folder")
		rigItemFolder.Name = tostring(rigItemIdx)
		rigItemFolder.Parent = saveVal
	end
	local rigJointsRoot = rigItemFolder:FindFirstChild("Rig")
	if not rigJointsRoot then
		rigJointsRoot = Instance.new("Folder")
		rigJointsRoot.Name = "Rig"
		rigJointsRoot.Parent = rigItemFolder
	end

	-- Build Motor6D hierarchy lookup for Moon's `_hier` path (e.g. LowerTorso.UpperTorso.Head.RBXFullFacePart)
	local motorByPart1 = {}
	for _, desc in ipairs(rigModel:GetDescendants()) do
		if desc:IsA("Motor6D") and desc.Part0 and desc.Part1 then
			motorByPart1[desc.Part1] = desc
		end
	end
	local rootPart = rigModel:FindFirstChild("HumanoidRootPart") or rigModel.PrimaryPart
	local function getMoonHierPath(part1)
		local chain = {}
		local cur = part1
		local guard = 0
		while cur and cur ~= rootPart and guard < 24 do
			table.insert(chain, 1, cur.Name)
			local m = motorByPart1[cur]
			cur = m and m.Part0 or nil
			guard += 1
		end
		return table.concat(chain, ".")
	end

	-- Index existing `_joint` folders by `_hier` value
	local jointFolderByHier = {}
	for _, ch in ipairs(rigJointsRoot:GetChildren()) do
		if ch:IsA("Folder") and ch.Name == "_joint" then
			local hVal = ch:FindFirstChild("_hier")
			if hVal and hVal:IsA("StringValue") and hVal.Value ~= "" then
				jointFolderByHier[hVal.Value] = ch
			end
		end
	end

	local function sameMoonCF(a, b)
		local a1,a2,a3,a4,a5,a6,a7,a8,a9,a10,a11,a12 = a:GetComponents()
		local b1,b2,b3,b4,b5,b6,b7,b8,b9,b10,b11,b12 = b:GetComponents()
		return math.abs(a1-b1)<1e-4 and math.abs(a2-b2)<1e-4 and math.abs(a3-b3)<1e-4
			and math.abs(a4-b4)<1e-4 and math.abs(a5-b5)<1e-4 and math.abs(a6-b6)<1e-4
			and math.abs(a7-b7)<1e-4 and math.abs(a8-b8)<1e-4 and math.abs(a9-b9)<1e-4
			and math.abs(a10-b10)<1e-4 and math.abs(a11-b11)<1e-4 and math.abs(a12-b12)<1e-4
	end

	local maxTick = 0
	local function writeMoonJointTrack(mot, keyList)
		if not mot or not mot.Part1 or #keyList == 0 then return 0 end
		local hier = getMoonHierPath(mot.Part1)
		if hier == "" then return 0 end
		local baseC1 = mot.C1
		local jf = jointFolderByHier[hier]
		if not jf then
			jf = Instance.new("Folder")
			jf.Name = "_joint"
			jf.Parent = rigJointsRoot
			local hv = Instance.new("StringValue")
			hv.Name = "_hier"
			hv.Value = hier
			hv.Parent = jf
			jointFolderByHier[hier] = jf
		end
		local defCf = jf:FindFirstChild("default")
		if not defCf or not defCf:IsA("CFrameValue") then
			if defCf then defCf:Destroy() end
			defCf = Instance.new("CFrameValue")
			defCf.Name = "default"
			defCf.Parent = jf
		end
		defCf.Value = baseC1

		local oldKfs = jf:FindFirstChild("_keyframes")
		if oldKfs then oldKfs:Destroy() end
		local kfsFolder = Instance.new("Folder")
		kfsFolder.Name = "_keyframes"
		kfsFolder.Parent = jf

		-- Deduplicate consecutive identical CFrame holds losslessly
		local nK = #keyList
		local written = 0
		for i = 1, nK do
			local item = keyList[i]
			local keep = (i == 1 or i == nK)
				or not (sameMoonCF(keyList[i - 1].cf, item.cf) and sameMoonCF(item.cf, keyList[i + 1].cf))
			if keep then
				local tk = math.max(0, math.floor(item.tick + 0.5))
				if tk > maxTick then maxTick = tk end
				local kfF = Instance.new("Folder")
				kfF.Name = tostring(tk)
				kfF.Parent = kfsFolder
				local vals = Instance.new("Folder")
				vals.Name = "Values"
				vals.Parent = kfF
				local v0 = Instance.new("CFrameValue")
				v0.Name = "0"
				v0.Value = baseC1 * item.cf:Inverse()
				v0.Parent = vals
				written += 1
			end
		end
		return written
	end

	local origDecal = findOriginalFaceDecal(head)
	local origTex = head:GetAttribute("FaceAnim_OrigTexture")
	if origTex == nil or origTex == "" then
		origTex = (origDecal and origDecal.Texture) or ""
		if origTex ~= "" then head:SetAttribute("FaceAnim_OrigTexture", origTex) end
	end

	local isHybrid = (data.mode == "HYBRID")
	local isFull = (data.mode == "FULL")
	local isDualEyes = (data.dual_eyes == true)
	local isPupilMode = (data.mode == "PUPIL" or data.pupil_enabled == true)
	local hasDualSwitch = (type(data.dual_eyes_keyframes) == "table" and #data.dual_eyes_keyframes > 0)
	local hasPupilSwitch = (type(data.pupil_enabled_keyframes) == "table" and #data.pupil_enabled_keyframes > 0)
	local hasExtraSwitch = (type(data.extra_enabled_keyframes) == "table" and #data.extra_enabled_keyframes > 0)
	local lim = (data.limit_enabled == true)
	local srcFps = tonumber(data.fps) or 24

	local function trackHasMove(tfList)
		if type(tfList) ~= "table" or #tfList == 0 then return false end
		for _, tf in ipairs(tfList) do
			if math.abs(tf.x or 0) > 1e-4 or math.abs(tf.y or 0) > 1e-4
				or math.abs((tf.sx or 1) - 1) > 1e-4 or math.abs((tf.sy or 1) - 1) > 1e-4
				or math.abs(tf.rot or 0) > 1e-4 then
				return true
			end
		end
		return false
	end

	local function injectMoonJointAndScale(fp, mot, tfList)
		if not fp or not mot or type(tfList) ~= "table" or #tfList == 0 then return 0 end
		local hasScale = false
		for _, tf in ipairs(tfList) do
			if math.abs((tf.sx or 1) - 1) > 1e-4 or math.abs((tf.sy or 1) - 1) > 1e-4 then
				hasScale = true
				break
			end
		end
		local sorted = {}
		for _, tf in ipairs(tfList) do table.insert(sorted, tf) end
		table.sort(sorted, function(a, b) return (tonumber(a.time_sec) or 0) < (tonumber(b.time_sec) or 0) end)

		local denseFrames = {}
		local seenF = {}
		local function addSample(tSec)
			local tk = math.max(0, math.floor(tSec * moonFps + 0.5))
			if not seenF[tk] then
				seenF[tk] = true
				table.insert(denseFrames, { tick = tk, t = tk / moonFps })
			end
		end
		addSample(0)
		for _, tf in ipairs(sorted) do addSample(tonumber(tf.time_sec) or 0) end
		local stepSec = 1 / math.max(1, srcFps)
		for i = 1, #sorted - 1 do
			local a, b = sorted[i], sorted[i + 1]
			local ta, tb = tonumber(a.time_sec) or 0, tonumber(b.time_sec) or 0
			local changed = math.abs((a.x or 0) - (b.x or 0)) > 1e-4
				or math.abs((a.y or 0) - (b.y or 0)) > 1e-4
				or math.abs((a.sx or 1) - (b.sx or 1)) > 1e-4
				or math.abs((a.sy or 1) - (b.sy or 1)) > 1e-4
				or math.abs((a.rot or 0) - (b.rot or 0)) > 1e-4
			if changed and tb > ta + 1e-4 then
				local t = ta + stepSec
				while t < tb - 1e-4 do
					addSample(t)
					t += stepSec
				end
			end
		end
		table.sort(denseFrames, function(a, b) return a.tick < b.tick end)

		local jointKeys = {}
		local sizeRaw = {}
		local baseW, baseH, baseZ = head.Size.X, head.Size.Y, fp.Size.Z
		for _, smp in ipairs(denseFrames) do
			local x, y, sx, sy, rot = sampleTransform(sorted, smp.t)
			local offsetCF = computeOrbitCFrame(head, x, y, lim, rot)
			table.insert(jointKeys, { tick = smp.tick, cf = offsetCF })
			if hasScale then
				local v = Vector3.new(math.max(0.05, baseW * math.abs(sx or 1)), math.max(0.05, baseH * math.abs(sy or 1)), baseZ)
				table.insert(sizeRaw, { tick = smp.tick, val = v })
			end
		end

		local written = writeMoonJointTrack(mot, jointKeys)
		if hasScale and #sizeRaw > 0 then
			local optSize = {}
			local nS = #sizeRaw
			for i = 1, nS do
				local keep = (i == 1 or i == nS)
					or not ((sizeRaw[i - 1].val - sizeRaw[i].val).Magnitude < 1e-4 and (sizeRaw[i].val - sizeRaw[i + 1].val).Magnitude < 1e-4)
				if keep then table.insert(optSize, sizeRaw[i]) end
			end
			local partItemIdx = findOrAddMoonItem(doc, fp, "BasePart")
			local m = writeMoonPropertyTrack(saveVal, partItemIdx, "Size", "Vector3Value", fp.Size, optSize, "Linear")
			if m > maxTick then maxTick = m end
			written += #optSize
		end
		return written
	end

	local channelsInjected = 0
	local totalKeys = 0
	local activeTickTimes = {}
	local CH_MAP = {
		face = { decal = "RBXFullFaceDecal", part = "RBXFullFacePart", motor = "FullFaceMotor", zExtra = 0.015 },
		eye = { decal = "RBXEyeDecal", part = "RBXEyePart", motor = "EyeMotor", zExtra = 0.018 },
		left_eye = { decal = "RBXLeftEyeDecal", part = "RBXLeftEyePart", motor = "LeftEyeMotor", zExtra = 0.019 },
		right_eye = { decal = "RBXRightEyeDecal", part = "RBXRightEyePart", motor = "RightEyeMotor", zExtra = 0.020 },
		pupil = { decal = "RBXPupilDecal", part = "RBXPupilPart", motor = "PupilMotor", zExtra = 0.032 },
		left_pupil = { decal = "RBXLeftPupilDecal", part = "RBXLeftPupilPart", motor = "LeftPupilMotor", zExtra = 0.0324 },
		right_pupil = { decal = "RBXRightPupilDecal", part = "RBXRightPupilPart", motor = "RightPupilMotor", zExtra = 0.0328 },
		mouth = { decal = "RBXMouthDecal", part = "RBXMouthPart", motor = "MouthMotor", zExtra = 0.022 },
		extra = { decal = "RBXExtraDecal", part = "RBXExtraPart", motor = "ExtraMotor", zExtra = 0.036 },
	}

	local faceHasMove = trackHasMove(data.face_transforms)
	local animateOrigOnFullFace = faceHasMove and (origTex ~= "")

	local function processMoonChannel(chKey, kfList, tfList, hybridRole)
		local hasKfList = (type(kfList) == "table" and #kfList > 0)
		local hasMove = trackHasMove(tfList)
		if not hasKfList and not (chKey == "face" and animateOrigOnFullFace) then return end
		local info = CH_MAP[chKey]
		local targetObj = nil
		if hasMove or not isPluginCleanDecalMode(head) then
			head:SetAttribute("FaceAnim_SetupMode", "MOTOR6D")
			local fp, mot, dec = ensurePluginMotorDecalLayer(head, info.part, info.motor, info.zExtra)
			targetObj = dec
			if hasMove then
				totalKeys += injectMoonJointAndScale(fp, mot, tfList)
			end
		else
			targetObj = ensurePluginCleanDecalLayer(head, info.decal, chKey == "face" and 2 or (chKey == "mouth" and 4 or 3))
		end
		if not targetObj then return end

		local propKeys = {}
		local isPupilCh = (chKey == "pupil" or chKey == "left_pupil" or chKey == "right_pupil")
		local isExtraCh = (chKey == "extra" or chKey:sub(1, 6) == "extra_")
		local useSwitchGate = (hybridRole and type(data.layer_switch_keyframes) == "table" and #data.layer_switch_keyframes > 0)
		local useDualGate = hasDualSwitch and (chKey == "eye" or chKey == "left_eye" or chKey == "right_eye")
		local usePupilGate = isPupilCh and (hasPupilSwitch or isHybrid)
		local useExtraGate = isExtraCh and hasExtraSwitch

		if useSwitchGate or useDualGate or usePupilGate or useExtraGate then
			local fSet = { [0] = true }
			if hasKfList then
				for _, kf in ipairs(kfList) do fSet[math.max(0, math.floor((tonumber(kf.time_sec) or 0) * moonFps + 0.5))] = true end
			end
			if useSwitchGate or (isPupilCh and isHybrid) then
				for _, skf in ipairs(data.layer_switch_keyframes or {}) do fSet[math.max(0, math.floor((tonumber(skf.time_sec) or 0) * moonFps + 0.5))] = true end
			end
			if useDualGate then
				for _, dkf in ipairs(data.dual_eyes_keyframes) do fSet[math.max(0, math.floor((tonumber(dkf.time_sec) or 0) * moonFps + 0.5))] = true end
			end
			if usePupilGate and hasPupilSwitch then
				for _, pkf in ipairs(data.pupil_enabled_keyframes) do fSet[math.max(0, math.floor((tonumber(pkf.time_sec) or 0) * moonFps + 0.5))] = true end
			end
			if useExtraGate then
				for _, xkf in ipairs(data.extra_enabled_keyframes) do fSet[math.max(0, math.floor((tonumber(xkf.time_sec) or 0) * moonFps + 0.5))] = true end
			end
			local sortedF = {}
			for tk in pairs(fSet) do table.insert(sortedF, tk) end
			table.sort(sortedF)
			local lastVal = nil
			for _, tk in ipairs(sortedF) do
				local tSec = tk / moonFps
				local visible = true
				if useSwitchGate then
					local sw = sampleStep(data.layer_switch_keyframes, tSec)
					local useSplit = (sw ~= nil and (tonumber(sw.mode) or 0) >= 1)
					visible = (hybridRole == "SPLIT" and useSplit) or (hybridRole == "FULL" and not useSplit)
				end
				if visible and useDualGate then
					local dek = sampleStep(data.dual_eyes_keyframes, tSec)
					local isDualNow = (dek ~= nil and dek.enabled == true)
					if chKey == "eye" then visible = not isDualNow else visible = isDualNow end
				end
				if visible and isPupilCh then
					if isHybrid and type(data.layer_switch_keyframes) == "table" and #data.layer_switch_keyframes > 0 then
						local sw = sampleStep(data.layer_switch_keyframes, tSec)
						if (tonumber(sw and sw.mode) or 0) < 2 then visible = false end
					end
					if visible and hasPupilSwitch then
						local pek = sampleStep(data.pupil_enabled_keyframes, tSec)
						if not (pek and pek.enabled == true) then visible = false end
					end
					if visible and hasDualSwitch then
						local dek = sampleStep(data.dual_eyes_keyframes, tSec)
						local isDualNow = (dek ~= nil and dek.enabled == true)
						if chKey == "pupil" then visible = not isDualNow else visible = isDualNow end
					end
				end
				if visible and useExtraGate then
					local xek = sampleStep(data.extra_enabled_keyframes, tSec)
					if not (xek and xek.enabled == true) then visible = false end
				end
				local url = ""
				if visible then
					local k = hasKfList and sampleStep(kfList, tSec) or nil
					url = (k and k.roblox_texture_url) or ""
					if url == "" and chKey == "face" and animateOrigOnFullFace then url = origTex end
				end
				if url ~= lastVal then
					table.insert(propKeys, { tick = tk, val = url })
					activeTickTimes[tk] = true
					lastVal = url
				end
			end
		else
			local seen = {}
			if hasKfList then
				for _, kf in ipairs(kfList) do
					local tk = math.max(0, math.floor((tonumber(kf.time_sec) or 0) * moonFps + 0.5))
					local url = kf.roblox_texture_url or ""
					if url == "" and chKey == "face" and animateOrigOnFullFace then url = origTex end
					if not seen[tk] then
						seen[tk] = true
						table.insert(propKeys, { tick = tk, val = url })
						activeTickTimes[tk] = true
					end
				end
			end
			table.sort(propKeys, function(a, b) return a.tick < b.tick end)
			local initUrl = (chKey == "face" and animateOrigOnFullFace) and origTex or ""
			if #propKeys == 0 or propKeys[1].tick > 0 then
				table.insert(propKeys, 1, { tick = 0, val = initUrl })
				activeTickTimes[0] = true
			end
		end

		if #propKeys > 0 then
			local itemIdx = findOrAddMoonItem(doc, targetObj, "Decal")
			local m = writeMoonPropertyTrack(saveVal, itemIdx, "Texture", "StringValue", "", propKeys, "Constant")
			if m > maxTick then maxTick = m end
			local transKeys = {}
			local lastTr = nil
			for _, pk in ipairs(propKeys) do
				local trVal = (pk.val ~= nil and pk.val ~= "") and 0 or 1
				if trVal ~= lastTr then
					table.insert(transKeys, { tick = pk.tick, val = trVal })
					lastTr = trVal
				end
			end
			if #transKeys > 0 then
				local mt = writeMoonPropertyTrack(saveVal, itemIdx, "Transparency", "NumberValue", 1, transKeys, "Constant")
				if mt > maxTick then maxTick = mt end
			end
			channelsInjected += 1
			totalKeys += #propKeys
		end
	end

	local function combineEyePupilTransforms(eyeTfs, pupilTfs)
		if type(eyeTfs) ~= "table" or #eyeTfs == 0 then return pupilTfs end
		if type(pupilTfs) ~= "table" or #pupilTfs == 0 then return eyeTfs end
		local tSet = {}
		for _, k in ipairs(eyeTfs) do tSet[tonumber(k.time_sec) or 0] = true end
		for _, k in ipairs(pupilTfs) do tSet[tonumber(k.time_sec) or 0] = true end
		local times = {}
		for ts in pairs(tSet) do table.insert(times, ts) end
		table.sort(times)
		local out = {}
		for _, ts in ipairs(times) do
			local ex, ey, esx, esy, erot = sampleTransform(eyeTfs, ts)
			local px, py, psx, psy, prot = sampleTransform(pupilTfs, ts)
			table.insert(out, { time_sec = ts, x = ex + px, y = ey + py, sx = esx * psx, sy = esy * psy, rot = erot + prot })
		end
		return out
	end

	if isFull then
		processMoonChannel("face", data.face_keyframes, data.face_transforms, nil)
	elseif isHybrid then
		processMoonChannel("face", data.face_keyframes, data.face_transforms, "FULL")
		if hasDualSwitch then
			processMoonChannel("eye", data.eye_keyframes, data.eye_transforms, "SPLIT")
			processMoonChannel("left_eye", data.left_eye_keyframes, data.left_eye_transforms, "SPLIT")
			processMoonChannel("right_eye", data.right_eye_keyframes, data.right_eye_transforms, "SPLIT")
		elseif isDualEyes then
			processMoonChannel("left_eye", data.left_eye_keyframes, data.left_eye_transforms, "SPLIT")
			processMoonChannel("right_eye", data.right_eye_keyframes, data.right_eye_transforms, "SPLIT")
		else
			processMoonChannel("eye", data.eye_keyframes, data.eye_transforms, "SPLIT")
		end
		if data.pupil_enabled or hasPupilSwitch then
			processMoonChannel("pupil", data.pupil_keyframes, combineEyePupilTransforms(data.eye_transforms, data.pupil_transforms), "SPLIT")
			processMoonChannel("left_pupil", data.left_pupil_keyframes, combineEyePupilTransforms(data.eye_transforms, data.left_pupil_transforms), "SPLIT")
			processMoonChannel("right_pupil", data.right_pupil_keyframes, combineEyePupilTransforms(data.eye_transforms, data.right_pupil_transforms), "SPLIT")
		end
		processMoonChannel("mouth", data.mouth_keyframes, data.mouth_transforms, "SPLIT")
	else
		if hasDualSwitch then
			processMoonChannel("eye", data.eye_keyframes, data.eye_transforms, nil)
			processMoonChannel("left_eye", data.left_eye_keyframes, data.left_eye_transforms, nil)
			processMoonChannel("right_eye", data.right_eye_keyframes, data.right_eye_transforms, nil)
		elseif isDualEyes then
			processMoonChannel("left_eye", data.left_eye_keyframes, data.left_eye_transforms, nil)
			processMoonChannel("right_eye", data.right_eye_keyframes, data.right_eye_transforms, nil)
		else
			processMoonChannel("eye", data.eye_keyframes, data.eye_transforms, nil)
		end
		if isPupilMode or data.pupil_enabled or hasPupilSwitch then
			processMoonChannel("pupil", data.pupil_keyframes, combineEyePupilTransforms(data.eye_transforms, data.pupil_transforms), nil)
			processMoonChannel("left_pupil", data.left_pupil_keyframes, combineEyePupilTransforms(data.eye_transforms, data.left_pupil_transforms), nil)
			processMoonChannel("right_pupil", data.right_pupil_keyframes, combineEyePupilTransforms(data.eye_transforms, data.right_pupil_transforms), nil)
		end
		processMoonChannel("mouth", data.mouth_keyframes, data.mouth_transforms, nil)
	end
	if data.extra_enabled or hasExtraSwitch then
		if type(data.extra_layers) == "table" and #data.extra_layers > 0 then
			for _, exLyr in ipairs(data.extra_layers) do
				local idx = tonumber(exLyr.index) or 1
				local cKey = (idx == 1) and "extra" or ("extra_" .. idx)
				if not CH_MAP[cKey] then
					CH_MAP[cKey] = {
						decal = "RBXExtraDecal_" .. idx,
						part = "RBXExtraPart_" .. idx,
						motor = "ExtraMotor_" .. idx,
						zExtra = 0.036 + (idx - 1) * 0.002,
					}
				end
				processMoonChannel(cKey, exLyr.keyframes, exLyr.transforms, nil)
			end
		else
			processMoonChannel("extra", data.extra_keyframes, data.extra_transforms, nil)
		end
	end

	-- Auto-hide original Head.face Decal whenever custom face is active
	if origDecal and channelsInjected > 0 then
		local sortedTicks = {}
		for tk in pairs(activeTickTimes) do table.insert(sortedTicks, tk) end
		table.sort(sortedTicks)
		if #sortedTicks == 0 or sortedTicks[1] > 0 then table.insert(sortedTicks, 1, 0) end
		local transKeys = {}
		local lastTrans = nil
		for _, tk in ipairs(sortedTicks) do
			local tSec = tk / moonFps
			local anyOn = false
			local function isOn(track)
				local k = sampleStep(track, tSec)
				return (k ~= nil and k.roblox_texture_url ~= nil and k.roblox_texture_url ~= "")
			end
			if isFull then
				anyOn = animateOrigOnFullFace or isOn(data.face_keyframes)
			elseif isHybrid then
				local sw = sampleStep(data.layer_switch_keyframes, tSec)
				local useSplit = (sw ~= nil and (tonumber(sw.mode) or 0) >= 1)
				if useSplit then
					anyOn = isOn(data.eye_keyframes) or isOn(data.left_eye_keyframes) or isOn(data.right_eye_keyframes) or isOn(data.mouth_keyframes)
				else
					anyOn = animateOrigOnFullFace or isOn(data.face_keyframes)
				end
			else
				anyOn = isOn(data.eye_keyframes) or isOn(data.left_eye_keyframes) or isOn(data.right_eye_keyframes) or isOn(data.mouth_keyframes)
			end
			local tr = anyOn and 1 or 0
			if tr ~= lastTrans then
				table.insert(transKeys, { tick = tk, val = tr })
				lastTrans = tr
			end
		end
		if #transKeys > 0 then
			local itemIdx = findOrAddMoonItem(doc, origDecal, "Decal")
			writeMoonPropertyTrack(saveVal, itemIdx, "Transparency", "NumberValue", 0, transKeys, "Constant")
		end
	end

	-- Phase 3: Optional Body Animation Injection into Moon Rig `_joint` folders (R6 & R15)
	local bodyNote = ""
	if C.includeBodyInInject and C.extractBodyPoseTracks then
		local srcBodyKfs = boundBodyKfs
		if (not srcBodyKfs or not srcBodyKfs.Parent) and rigModel then
			srcBodyKfs = resolveTargetBodyKfs(rigModel)
		end
		if srcBodyKfs and srcBodyKfs:IsA("KeyframeSequence") then
			local bTracks, bBones = C.extractBodyPoseTracks(srcBodyKfs)
			if bBones > 0 then
				local motorByName = {}
				for _, desc in ipairs(rigModel:GetDescendants()) do
					if desc:IsA("Motor6D") and desc.Part1 then
						motorByName[desc.Part1.Name] = desc
					end
				end
				local bodyKeyTotal = 0
				local injectedBones = 0
				for boneName, kList in pairs(bTracks) do
					local mot = motorByName[boneName]
					if mot then
						local byTick = {}
						local tickList = {}
						for _, k in ipairs(kList) do
							local tk = math.max(0, math.floor(k.t * moonFps + 0.5))
							if not byTick[tk] then table.insert(tickList, tk) end
							byTick[tk] = k.cf
						end
						table.sort(tickList)
						local jKeys = {}
						for _, tk in ipairs(tickList) do
							table.insert(jKeys, { tick = tk, cf = byTick[tk] })
						end
						local w = writeMoonJointTrack(mot, jKeys)
						if w > 0 then
							bodyKeyTotal += w
							injectedBones += 1
						end
					end
				end
				totalKeys += bodyKeyTotal
				bodyNote = string.format(" + Body(%d bones, %d KFs)", injectedBones, bodyKeyTotal)
			end
		end
	end

	local durTick = math.floor((tonumber(data.duration_sec) or 0) * moonFps + 0.5)
	doc.Information.Length = math.max(tonumber(doc.Information.Length) or 300, maxTick, durTick)
	doc.Information.Modified = os.time()
	saveVal.Value = HttpService:JSONEncode(doc)

	local rigKind = (rigModel and rigModel:FindFirstChild("UpperTorso")) and "R15" or "R6"
	local spTag = fromSavedPack and (" [Saved Pack: " .. fromSavedPack .. "]") or ""
	print(string.format("[KanirFace -> Moon] OK: %s / %s (%s) | ch=%d | keys=%d | fps=%d | len=%d%s%s", rigModel.Name, saveVal.Name, rigKind, channelsInjected, totalKeys, moonFps, doc.Information.Length, bodyNote, spTag))
	Selection:Set({saveVal})
	setStatus((fromSavedPack and ("[Saved Pack: " .. fromSavedPack .. "] ") or "") .. string.format(L("ok_moon_inject"), saveVal.Name, channelsInjected, totalKeys) .. bodyNote, C.green)
	end)
	end
	refreshMoonSaves(getSelectedMoonSave())
	local _sv = getSelectedMoonSave()
	if not _sv or not C.fpsGuard then _doInject(); return end
	C.fpsGuard.checkAndRun("Moon Animator 2", _sv.Name, C.peekSaveFps("Moon", _sv), _doInject)
end)

moonBakeBtn.MouseButton1Click:Connect(function()
	C.runSafe("Cutscene", function()
	local fromSavedPack = C.activeSavedPackName
	local payload
	local totalFound = 0
	local modNameSuffix
	local sourceNote

	-- 1) If user pasted Blender JSON directly (Moon-free workflow!), ALWAYS use that first!
	local pastedTxt = jsonInput.Text
	if pastedTxt and pastedTxt:match("%S") then
		local ok, data = pcall(function() return HttpService:JSONDecode(pastedTxt) end)
		if ok and type(data) == "table" then
			payload = data
			totalFound = #(data.face_keyframes or {}) + #(data.eye_keyframes or {}) + #(data.left_eye_keyframes or {}) + #(data.right_eye_keyframes or {}) + #(data.mouth_keyframes or {})
			modNameSuffix = tostring(os.time() % 100000)
			sourceNote = "Blender JSON"
		end
	end

	-- 2) Otherwise, read face tracks from the selected Moon Animator 2 Save (optional workflow)
	if not payload then
		refreshMoonSaves(getSelectedMoonSave())
		local saveVal = getSelectedMoonSave()
		local faceKfs, eyeKfs, mouthKfs = {}, {}, {}
		local maxTick = 0

		if saveVal then
			local doc = decodeOrInitMoonDoc(saveVal)
			local function readTextureTrack(itemIdx, outList)
				local f = saveVal:FindFirstChild(tostring(itemIdx))
				local texF = f and f:FindFirstChild("Texture")
				if not texF then return end
				for _, ch in ipairs(texF:GetChildren()) do
					local tk = tonumber(ch.Name)
					if tk then
						local vals = ch:FindFirstChild("Values")
						local v0 = vals and vals:FindFirstChild("0")
						local url = (v0 and v0:IsA("StringValue")) and v0.Value or ""
						if tk > maxTick then maxTick = tk end
						table.insert(outList, {
							frame = tk,
							tick = tk,
							time_sec = math.floor((tk / MOON_FPS) * 10000 + 0.5) / 10000,
							roblox_texture_url = url,
						})
					end
				end
				table.sort(outList, function(a, b) return a.tick < b.tick end)
			end

			for idx, item in ipairs(doc.Items) do
				if type(item) == "table" and type(item.Path) == "table" and item.Path.ItemType == "Decal" then
					local names = item.Path.InstanceNames or {}
					local last = names[#names] or ""
					local prev = names[#names - 1] or ""
					if last == "RBXFullFaceDecal" or prev == "RBXFullFacePart" then
						readTextureTrack(idx, faceKfs)
					elseif last == "RBXEyeDecal" or prev == "RBXEyePart" then
						readTextureTrack(idx, eyeKfs)
					elseif last == "RBXMouthDecal" or prev == "RBXMouthPart" then
						readTextureTrack(idx, mouthKfs)
					end
				end
			end
		end

		totalFound = #faceKfs + #eyeKfs + #mouthKfs
		if totalFound > 0 and saveVal then
			local mode = (#eyeKfs > 0 or #mouthKfs > 0) and "SPLIT" or "FULL"
			payload = {
				schema = "rbx_face_animator.v3",
				source = "MoonAnimator2:" .. saveVal.Name,
				mode = mode,
				fps = MOON_FPS,
				duration_sec = math.max(0.1, math.floor((maxTick / MOON_FPS) * 10000 + 0.5) / 10000),
				face_keyframes = (mode == "FULL") and faceKfs or nil,
				eye_keyframes = (mode == "SPLIT") and eyeKfs or nil,
				mouth_keyframes = (mode == "SPLIT") and mouthKfs or nil,
			}
			modNameSuffix = saveVal.Name:gsub("[^%w_]", "_")
			sourceNote = "Moon Animator 2 (" .. saveVal.Name .. ")"
		else
			local data = C.loadFaceData and C.loadFaceData() or nil
			if not data then
				setStatus(L("err_moon_no_face"), C.red)
				return
			end
			payload = data
			totalFound = #(data.face_keyframes or {}) + #(data.eye_keyframes or {}) + #(data.left_eye_keyframes or {}) + #(data.right_eye_keyframes or {}) + #(data.mouth_keyframes or {})
			modNameSuffix = tostring(os.time() % 100000)
			sourceNote = "Blender JSON"
		end
	end

	ensurePlayerModule()
	local cutscenesRoot = ReplicatedStorage:FindFirstChild("RBXCutscenes")
	if not cutscenesRoot then
		cutscenesRoot = Instance.new("Folder")
		cutscenesRoot.Name = "RBXCutscenes"
		cutscenesRoot.Parent = ReplicatedStorage
	end

	local function sanitizePackName(rawName)
		local s = tostring(rawName or ""):match("^%s*(.-)%s*$") or ""
		s = s:gsub("[^%w_]", "_"):gsub("_+", "_"):gsub("^_+", ""):gsub("_+$", "")
		if s ~= "" and s:match("^%d") then
			s = "Cutscene_" .. s
		end
		return s
	end

	local cleanCustomName = sanitizePackName(cutsceneNameInput.Text)
	local packName = (cleanCustomName ~= "") and cleanCustomName or ("Cutscene_" .. modNameSuffix)
	local _, rigModel = findHeadFromSelection()
	local bodyKfs = resolveTargetBodyKfs(rigModel)
	C.writeCutscenePack(packName, payload, bodyKfs, sourceNote, totalFound, fromSavedPack)
	end)
end)

-- ============================================================================
-- SHARED CUTSCENE PACK WRITER + SAVE-TO-CUTSCENE EXPORTERS (MOON & PHASE)
-- Converts Moon Animator 2 / Phase Animator saves directly into in-game RBXCutscenes!
-- ============================================================================
do
	function C.writeCutscenePack(packName, payload, bodyKfs, sourceNote, totalFound, fromSavedPack)
		ensurePlayerModule()
		local cutscenesRoot = ReplicatedStorage:FindFirstChild("RBXCutscenes")
		if not cutscenesRoot then
			cutscenesRoot = Instance.new("Folder")
			cutscenesRoot.Name = "RBXCutscenes"
			cutscenesRoot.Parent = ReplicatedStorage
		end
		local existingPack = cutscenesRoot:FindFirstChild(packName)
		if existingPack then existingPack:Destroy() end

		local pack = Instance.new("Folder")
		pack.Name = packName
		pack.Parent = cutscenesRoot

		local encoded = HttpService:JSONEncode(payload)
		writeFaceDataModule(pack, "FaceData", encoded, "-- RBX Face Studio v5.50 — FaceData (" .. tostring(sourceNote or "Cutscene") .. ")")
		ensureFaceAssetsFolder(pack, "FaceAssets", payload)

		local hasBodyNote = ""
		local hasBodyAnim = false
		local bodyDur = 0
		if bodyKfs and bodyKfs:IsA("KeyframeSequence") then
			local cloneKfs = bodyKfs:Clone()
			for _, desc in ipairs(cloneKfs:GetDescendants()) do
				if desc:IsA("Pose") and FACE_ONLY_PARTS[desc.Name] then
					desc:Destroy()
				end
			end
			for _, kf in ipairs(cloneKfs:GetKeyframes()) do
				if kf.Time > bodyDur then bodyDur = kf.Time end
			end
			cloneKfs.Name = "BodyAnim"
			cloneKfs.Parent = pack
			hasBodyNote = " + BodyAnim"
			hasBodyAnim = true
		end

		local idVal = Instance.new("StringValue")
		idVal.Name = "BodyAnimId"
		idVal.Value = ""
		idVal.Parent = pack

		local faceDur = tonumber(payload.duration_sec) or 0
		local infoDuration = math.floor(math.max(faceDur, bodyDur, 0.01) * 100 + 0.5) / 100
		local infoFps = tonumber(payload.fps) or 30
		local infoMode = tostring(payload.mode or "SPLIT"):gsub('["\\]', "")

		local playMod = Instance.new("ModuleScript")
		playMod.Name = "Play"
		playMod.Source = [[-- RBX Face Studio v5.50 — Unified Cutscene Pack Player
-- === USAGE (1 LINE) ===
--   local Cutscene = require(game.ReplicatedStorage.RBXCutscenes.]] .. packName .. [[.Play)
--   local handle = Cutscene.Start(characterRig, false) -- true = looped
--   handle:Wait() -- Wait until cutscene finishes (great for chaining!)
--   -- Controls: handle:Pause() / handle:Resume() / handle:Stop() / handle.Completed:Connect(fn)
--   -- Or play by name from anywhere:
--   --   local RBXFacePlayer = require(game.ReplicatedStorage.RBXFacePlayer)
--   --   RBXFacePlayer.PlayPack(characterRig, "]] .. packName .. [[", false):Wait()
--
-- For published games: right-click 'BodyAnim' in this folder -> Save to Roblox -> paste ID into 'BodyAnimId'.
-- In Studio Playtest (F5): works IMMEDIATELY even if 'BodyAnimId' is empty!

export type CutsceneInfo = {
	Name: string,
	Duration: number,
	FPS: number,
	Mode: string,
	HasBodyAnim: boolean,
	HasFaceAnim: boolean,
}

local ReplicatedStorage = game:GetService("ReplicatedStorage")
local RunService = game:GetService("RunService")
local KeyframeSequenceProvider = game:GetService("KeyframeSequenceProvider")
local RBXFacePlayer = require(ReplicatedStorage:WaitForChild("RBXFacePlayer"))

local pack = script.Parent
local faceData = require(pack:WaitForChild("FaceData"))
local faceAssets = pack:FindFirstChild("FaceAssets")
local cachedLocalId = nil
local warnedMissingBodyId = false

local Cutscene = {}

Cutscene.Info = {
	Name = pack.Name,
	Duration = ]] .. tostring(infoDuration) .. [[,
	FPS = ]] .. tostring(infoFps) .. [[,
	Mode = "]] .. infoMode .. [[",
	HasBodyAnim = ]] .. (hasBodyAnim and "true" or "false") .. [[,
	HasFaceAnim = true,
} :: CutsceneInfo

function Cutscene.Preload(): number
	return RBXFacePlayer.Preload(faceData, faceAssets)
end

-- Auto-preload FaceAssets Decals in background as soon as this cutscene is required
task.spawn(Cutscene.Preload)

function Cutscene.Start(characterRig: Instance, looped: boolean?): RBXFacePlayer.CutsceneHandle?
	local bodyAnimId = nil
	local idVal = pack:FindFirstChild("BodyAnimId")
	if idVal and idVal:IsA("StringValue") and idVal.Value ~= "" then
		bodyAnimId = idVal.Value
	else
		local bodyKfs = pack:FindFirstChild("BodyAnim")
		if bodyKfs and bodyKfs:IsA("KeyframeSequence") then
			if not RunService:IsStudio() then
				if not warnedMissingBodyId then
					warnedMissingBodyId = true
					warn("[RBXFaceStudio] Cutscene '" .. pack.Name .. "' has BodyAnim but 'BodyAnimId' is empty! Publish BodyAnim to Roblox and paste its rbxassetid:// into BodyAnimId for live games.")
				end
			else
				if not cachedLocalId then
					local ok, regId = pcall(function()
						return KeyframeSequenceProvider:RegisterKeyframeSequence(bodyKfs)
					end)
					if ok and regId then
						cachedLocalId = regId
					end
				end
				bodyAnimId = cachedLocalId
			end
		end
	end
	return RBXFacePlayer.PlayCutscene(characterRig, bodyAnimId, faceData, looped == true)
end

return Cutscene
]]
		playMod.Parent = pack

		local spTag = fromSavedPack and (" [Saved Pack: " .. fromSavedPack .. "]") or ""
		print(string.format("[KanirFace -> Cutscene] OK: %s | keys=%d | fps=%s | dur=%.2fs | mode=%s | body=%s%s", pack.Name, tonumber(totalFound) or 0, tostring(infoFps), tonumber(infoDuration) or 0, tostring(infoMode), tostring(hasBodyAnim), spTag))
		Selection:Set({pack})
		setStatus((fromSavedPack and ("[Saved Pack: " .. fromSavedPack .. "] ") or "") .. string.format(L("ok_moon_bake"), pack.Name, tonumber(totalFound) or 0, hasBodyNote), C.green)
		return pack
	end

	local function sanitizeSavePackName(rawName, prefix)
		local s = tostring(rawName or ""):match("^%s*(.-)%s*$") or ""
		s = s:gsub("[^%w_]", "_"):gsub("_+", "_"):gsub("^_+", ""):gsub("_+$", "")
		if s == "" then s = prefix .. "_" .. tostring(os.time() % 100000) end
		if s:match("^%d") then s = prefix .. "_" .. s end
		return s
	end

	local function r4(x)
		return math.floor((x or 0) * 10000 + 0.5) / 10000
	end

	-- Inverse of computeOrbitCFrame(head, x, y, false, rot)
	local function inverseOrbitCF(head, cf)
		local hY = (head and head.Size.Y) or 1
		local y = cf.Position.Y / math.max(0.01, hY * 0.85)
		local _, yaw, roll = cf:ToEulerAnglesYXZ()
		local x = yaw / 1.48
		return r4(x), r4(y), r4(roll)
	end

	-- Build hierarchical KeyframeSequence from bodyTracks[boneName] = { {t=sec, cf=CFrame}, ... }
	local function buildBodyKfsFromTracks(rigModel, bodyTracks, kfsName)
		if not rigModel or not next(bodyTracks) then return nil end
		local parentMap = {}
		local motorByPart1 = {}
		for _, desc in ipairs(rigModel:GetDescendants()) do
			if desc:IsA("Motor6D") and desc.Part0 and desc.Part1 then
				parentMap[desc.Part1.Name] = desc.Part0.Name
				motorByPart1[desc.Part1.Name] = desc
			end
		end
		local rootPart = rigModel:FindFirstChild("HumanoidRootPart") or rigModel.PrimaryPart
		local rootName = rootPart and rootPart.Name or "HumanoidRootPart"

		local allTimesMap = {}
		local boneAtTime = {}
		for bName, list in pairs(bodyTracks) do
			boneAtTime[bName] = {}
			for _, item in ipairs(list) do
				local tk = string.format("%.4f", item.t)
				allTimesMap[tk] = item.t
				boneAtTime[bName][tk] = item.cf
			end
		end
		local sortedTimes = {}
		for _, tv in pairs(allTimesMap) do table.insert(sortedTimes, tv) end
		table.sort(sortedTimes)
		if #sortedTimes == 0 then return nil end

		local kfs = Instance.new("KeyframeSequence")
		kfs.Name = kfsName or "BodyAnim"
		kfs.Loop = false
		kfs.Priority = Enum.AnimationPriority.Action

		for _, tSec in ipairs(sortedTimes) do
			local tk = string.format("%.4f", tSec)
			local kf = Instance.new("Keyframe")
			kf.Time = tSec
			local poseByName = {}
			local function ensurePose(name)
				if poseByName[name] then return poseByName[name] end
				local p = Instance.new("Pose")
				p.Name = name
				p.Weight = 0
				p.CFrame = CFrame.identity
				if name == rootName then
					p.Parent = kf
				else
					local parName = parentMap[name]
					if parName and parName ~= name then
						p.Parent = ensurePose(parName)
					else
						p.Parent = kf
					end
				end
				poseByName[name] = p
				return p
			end
			for bName, tMap in pairs(boneAtTime) do
				local cf = tMap[tk]
				if cf then
					local p = ensurePose(bName)
					p.CFrame = cf
					p.Weight = 1
				end
			end
			kfs:AddKeyframe(kf)
		end
		return kfs
	end

	-- Map Roblox face part / decal names to rbx_face_animator channel keys
	local function mapPartOrDecalToChannel(partName, decalName)
		local p = partName or ""
		local d = decalName or ""
		if p == "RBXFullFacePart" or d == "RBXFullFaceDecal" or d == "RBXFullFaceFaceDecal" then return "face"
		elseif p == "RBXEyePart" or d == "RBXEyeDecal" or d == "RBXEyeFaceDecal" then return "eye"
		elseif p == "RBXLeftEyePart" or d == "RBXLeftEyeDecal" or d == "RBXLeftEyeFaceDecal" then return "left_eye"
		elseif p == "RBXRightEyePart" or d == "RBXRightEyeDecal" or d == "RBXRightEyeFaceDecal" then return "right_eye"
		elseif p == "RBXPupilPart" or d == "RBXPupilDecal" or d == "RBXPupilFaceDecal" then return "pupil"
		elseif p == "RBXLeftPupilPart" or d == "RBXLeftPupilDecal" or d == "RBXLeftPupilFaceDecal" then return "left_pupil"
		elseif p == "RBXRightPupilPart" or d == "RBXRightPupilDecal" or d == "RBXRightPupilFaceDecal" then return "right_pupil"
		elseif p == "RBXMouthPart" or d == "RBXMouthDecal" or d == "RBXMouthFaceDecal" then return "mouth"
		elseif p == "RBXExtraPart" or d == "RBXExtraDecal" or d == "RBXExtraFaceDecal1" then return "extra_1"
		else
			local idx = p:match("^RBXExtraPart_(%d+)$") or d:match("^RBXExtraFaceDecal(%d+)$") or d:match("^RBXExtraDecal_(%d+)$")
			if idx then return "extra_" .. idx end
		end
		return nil
	end

	-- Combine Texture + Transparency step lists into unified RBXFacePlayer keyframes
	local function combineTexAndTrans(texList, transList, fps)
		local tSet = { [0] = true }
		for _, k in ipairs(texList or {}) do tSet[k.t] = true end
		for _, k in ipairs(transList or {}) do tSet[k.t] = true end
		local times = {}
		for t in pairs(tSet) do table.insert(times, t) end
		table.sort(times)
		local function stepVal(list, t, def)
			local res = def
			for _, k in ipairs(list or {}) do
				if k.t <= t + 1e-5 then res = k.v else break end
			end
			return res
		end
		local out = {}
		local lastUrl = nil
		for _, t in ipairs(times) do
			local tr = stepVal(transList, t, 0)
			local tex = stepVal(texList, t, "")
			local url = (tr >= 0.5) and "" or tex
			if url ~= lastUrl then
				local fr = math.floor(t * fps + 0.5)
				table.insert(out, {
					frame = fr,
					tick = fr,
					time_sec = r4(t),
					roblox_texture_url = url,
				})
				lastUrl = url
			end
		end
		return out
	end

	-- Combine Motor6D offset CFrames + BasePart.Size tracks into RBXFacePlayer transforms
	local function combineJointAndSize(head, cfList, sizeList)
		local tSet = {}
		for _, k in ipairs(cfList or {}) do tSet[k.t] = true end
		for _, k in ipairs(sizeList or {}) do tSet[k.t] = true end
		local times = {}
		for t in pairs(tSet) do table.insert(times, t) end
		table.sort(times)
		if #times == 0 then return nil end

		local hX = (head and head.Size.X) or 1
		local hY = (head and head.Size.Y) or 1
		local function sampleCF(t)
			if not cfList or #cfList == 0 then return CFrame.identity end
			if t <= cfList[1].t then return cfList[1].cf end
			local n = #cfList
			if t >= cfList[n].t then return cfList[n].cf end
			for i = 1, n - 1 do
				local a, b = cfList[i], cfList[i + 1]
				if t >= a.t and t <= b.t then
					local dt = b.t - a.t
					if dt < 1e-6 then return a.cf end
					return a.cf:Lerp(b.cf, (t - a.t) / dt)
				end
			end
			return cfList[n].cf
		end
		local function sampleSz(t)
			if not sizeList or #sizeList == 0 then return nil end
			if t <= sizeList[1].t then return sizeList[1].v end
			local n = #sizeList
			if t >= sizeList[n].t then return sizeList[n].v end
			for i = 1, n - 1 do
				local a, b = sizeList[i], sizeList[i + 1]
				if t >= a.t and t <= b.t then
					local dt = b.t - a.t
					if dt < 1e-6 then return a.v end
					return a.v:Lerp(b.v, (t - a.t) / dt)
				end
			end
			return sizeList[n].v
		end

		local out = {}
		for _, t in ipairs(times) do
			local x, y, rot = inverseOrbitCF(head, sampleCF(t))
			local sz = sampleSz(t)
			local sx = sz and r4(sz.X / math.max(0.01, hX)) or 1
			local sy = sz and r4(sz.Y / math.max(0.01, hY)) or 1
			table.insert(out, { time_sec = r4(t), x = x, y = y, sx = sx, sy = sy, rot = rot })
		end
		return out
	end

	-- Assemble full rbx_face_animator.v3 payload from extracted per-channel keyframes & transforms
	local function buildFacePayloadFromExtracted(sourceTag, fps, durSec, chKfs, chTfs)
		local hasFace = chKfs.face and #chKfs.face > 0
		local hasSplit = (chKfs.eye and #chKfs.eye > 0) or (chKfs.left_eye and #chKfs.left_eye > 0)
			or (chKfs.right_eye and #chKfs.right_eye > 0) or (chKfs.mouth and #chKfs.mouth > 0)
		local hasDual = (chKfs.left_eye and #chKfs.left_eye > 0) or (chKfs.right_eye and #chKfs.right_eye > 0)
		local hasPupil = (chKfs.pupil and #chKfs.pupil > 0) or (chKfs.left_pupil and #chKfs.left_pupil > 0) or (chKfs.right_pupil and #chKfs.right_pupil > 0)
		local mode = (hasFace and hasSplit) and "HYBRID" or (hasSplit and "SPLIT" or "FULL")

		local function isActiveAt(list, t)
			local k = sampleStep(list, t)
			return (k ~= nil and k.roblox_texture_url ~= nil and k.roblox_texture_url ~= "")
		end

		-- Synthesize switch tracks so RBXFacePlayer plays Hybrid / Dual / Pupil / Extra identically!
		local layerSw, dualSw, pupilSw, extraSw = {}, {}, {}, {}
		local allTSet = { [0] = true }
		for _, list in pairs(chKfs) do
			for _, k in ipairs(list) do allTSet[k.time_sec] = true end
		end
		local allT = {}
		for t in pairs(allTSet) do table.insert(allT, t) end
		table.sort(allT)

		local lastMode, lastDual, lastPupil, lastExtra = nil, nil, nil, nil
		for _, t in ipairs(allT) do
			local fOn = isActiveAt(chKfs.face, t)
			local sOn = isActiveAt(chKfs.eye, t) or isActiveAt(chKfs.left_eye, t) or isActiveAt(chKfs.right_eye, t) or isActiveAt(chKfs.mouth, t)
			local pOn = isActiveAt(chKfs.pupil, t) or isActiveAt(chKfs.left_pupil, t) or isActiveAt(chKfs.right_pupil, t)
			local dOn = isActiveAt(chKfs.left_eye, t) or isActiveAt(chKfs.right_eye, t)
			local eOn = false
			for idx = 1, 8 do
				if isActiveAt(chKfs["extra_" .. idx], t) then eOn = true; break end
			end
			if mode == "HYBRID" then
				local mVal = pOn and 2 or (sOn and 1 or (fOn and 0 or (lastMode or 0)))
				if mVal ~= lastMode then
					table.insert(layerSw, { time_sec = t, mode = mVal })
					lastMode = mVal
				end
			end
			if hasDual and dOn ~= lastDual then
				table.insert(dualSw, { time_sec = t, enabled = dOn })
				lastDual = dOn
			end
			if hasPupil and pOn ~= lastPupil then
				table.insert(pupilSw, { time_sec = t, enabled = pOn })
				lastPupil = pOn
			end
			if eOn ~= lastExtra then
				table.insert(extraSw, { time_sec = t, enabled = eOn })
				lastExtra = eOn
			end
		end

		local extraLayers = {}
		for idx = 1, 8 do
			local ek = chKfs["extra_" .. idx]
			local et = chTfs["extra_" .. idx]
			if (ek and #ek > 0) or (et and #et > 0) then
				table.insert(extraLayers, { index = idx, keyframes = ek or {}, transforms = et or {} })
			end
		end

		local payload = {
			schema = "rbx_face_animator.v3",
			source = sourceTag,
			mode = mode,
			fps = fps,
			duration_sec = math.max(0.1, r4(durSec)),
			limit_enabled = false,
			dual_eyes = hasDual,
			pupil_enabled = hasPupil,
			extra_enabled = (#extraLayers > 0),
			face_keyframes = chKfs.face,
			face_transforms = chTfs.face,
			eye_keyframes = chKfs.eye,
			eye_transforms = chTfs.eye,
			left_eye_keyframes = chKfs.left_eye,
			left_eye_transforms = chTfs.left_eye,
			right_eye_keyframes = chKfs.right_eye,
			right_eye_transforms = chTfs.right_eye,
			pupil_keyframes = chKfs.pupil,
			pupil_transforms = chTfs.pupil,
			left_pupil_keyframes = chKfs.left_pupil,
			left_pupil_transforms = chTfs.left_pupil,
			right_pupil_keyframes = chKfs.right_pupil,
			right_pupil_transforms = chTfs.right_pupil,
			mouth_keyframes = chKfs.mouth,
			mouth_transforms = chTfs.mouth,
			extra_keyframes = chKfs.extra_1,
			extra_transforms = chTfs.extra_1,
			extra_layers = (#extraLayers > 0) and extraLayers or nil,
			layer_switch_keyframes = (#layerSw > 0) and layerSw or nil,
			dual_eyes_keyframes = (#dualSw > 0) and dualSw or nil,
			pupil_enabled_keyframes = (#pupilSw > 0) and pupilSw or nil,
			extra_enabled_keyframes = (#extraSw > 0) and extraSw or nil,
		}
		local totalK = 0
		for _, list in pairs(chKfs) do totalK += #list end
		return payload, totalK
	end

	-- 1) MOON ANIMATOR 2 SAVE -> CUTSCENE PACK
	if C.moonSaveBakeBtn then
		C.moonSaveBakeBtn.MouseButton1Click:Connect(function()
			C.runSafe("MoonBakePack", function()
				stopPreview(true)
				refreshMoonSaves(getSelectedMoonSave())
				local saveVal = getSelectedMoonSave()
				if not saveVal then
					setStatus(L("err_moon_none"), C.amber)
					return
				end
				local doc = decodeOrInitMoonDoc(saveVal)
				local moonFps = tonumber(doc.Information and doc.Information.FPS) or 60
				if moonFps <= 0 then moonFps = 60 end

				local rigModel = nil
				for _, item in ipairs(doc.Items or {}) do
					if type(item) == "table" and type(item.Path) == "table" and item.Path.ItemType == "Rig" then
						local names = item.Path.InstanceNames or {}
						local cur = game
						for ni = 2, #names do cur = cur and cur:FindFirstChild(names[ni]) or nil end
						if cur and cur:IsA("Model") then rigModel = cur; break end
					end
				end
				if not rigModel then local _, selRig = findHeadFromSelection(); rigModel = selRig end
				local head = rigModel and rigModel:FindFirstChild("Head")

				local bodyTracks = {}
				local faceCFs, faceSizes, faceTex, faceTrans = {}, {}, {}, {}
				local maxSec = (tonumber(doc.Information and doc.Information.Length) or 0) / moonFps

				for idx, item in ipairs(doc.Items or {}) do
					local itype = item.Path and item.Path.ItemType or ""
					local names = item.Path and item.Path.InstanceNames or {}
					local last = names[#names] or ""
					local prev = names[#names - 1] or ""
					local itemF = saveVal:FindFirstChild(tostring(idx))
					if itype == "Rig" and itemF and itemF:FindFirstChild("Rig") then
						for _, jf in ipairs(itemF.Rig:GetChildren()) do
							if jf:IsA("Folder") and jf.Name == "_joint" then
								local hv = jf:FindFirstChild("_hier")
								local defV = jf:FindFirstChild("default")
								local kfsF = jf:FindFirstChild("_keyframes")
								if hv and hv:IsA("StringValue") and defV and defV:IsA("CFrameValue") and kfsF then
									local boneName = hv.Value:match("[^%.]+$") or hv.Value
									local baseC1 = defV.Value
									local list = {}
									for _, kfF in ipairs(kfsF:GetChildren()) do
										local tk = tonumber(kfF.Name)
										local vals = kfF:FindFirstChild("Values")
										local v0 = vals and vals:FindFirstChild("0")
										if tk and v0 and v0:IsA("CFrameValue") then
											local tSec = tk / moonFps
											if tSec > maxSec then maxSec = tSec end
											-- Moon stores keyC1 = baseC1 * Transform:Inverse() -> Transform = keyC1:Inverse() * baseC1
											local tfCF = v0.Value:Inverse() * baseC1
											table.insert(list, { t = tSec, cf = tfCF })
										end
									end
									table.sort(list, function(a, b) return a.t < b.t end)
									local chKey = mapPartOrDecalToChannel(boneName, "")
									if chKey then
										faceCFs[chKey] = list
									elseif not FACE_ONLY_PARTS[boneName] and #list > 0 then
										bodyTracks[boneName] = list
									end
								end
							end
						end
					elseif itype == "Decal" and itemF then
						local chKey = mapPartOrDecalToChannel(prev, last)
						if chKey then
							local texF = itemF:FindFirstChild("Texture")
							if texF then
								local list = {}
								for _, ch in ipairs(texF:GetChildren()) do
									local tk = tonumber(ch.Name)
									local v0 = ch:FindFirstChild("Values") and ch.Values:FindFirstChild("0")
									if tk and v0 and v0:IsA("StringValue") then
										local tSec = tk / moonFps
										if tSec > maxSec then maxSec = tSec end
										table.insert(list, { t = tSec, v = v0.Value })
									end
								end
								table.sort(list, function(a, b) return a.t < b.t end)
								faceTex[chKey] = list
							end
							local trF = itemF:FindFirstChild("Transparency")
							if trF then
								local list = {}
								for _, ch in ipairs(trF:GetChildren()) do
									local tk = tonumber(ch.Name)
									local v0 = ch:FindFirstChild("Values") and ch.Values:FindFirstChild("0")
									if tk and v0 and v0:IsA("NumberValue") then
										local tSec = tk / moonFps
										if tSec > maxSec then maxSec = tSec end
										table.insert(list, { t = tSec, v = v0.Value })
									end
								end
								table.sort(list, function(a, b) return a.t < b.t end)
								faceTrans[chKey] = list
							end
						end
					elseif (itype == "BasePart" or itype == "Part") and itemF then
						local chKey = mapPartOrDecalToChannel(last, "")
						local szF = chKey and itemF:FindFirstChild("Size")
						if chKey and szF then
							local list = {}
							for _, ch in ipairs(szF:GetChildren()) do
								local tk = tonumber(ch.Name)
								local v0 = ch:FindFirstChild("Values") and ch.Values:FindFirstChild("0")
								if tk and v0 and v0:IsA("Vector3Value") then
									local tSec = tk / moonFps
									if tSec > maxSec then maxSec = tSec end
									table.insert(list, { t = tSec, v = v0.Value })
								end
							end
							table.sort(list, function(a, b) return a.t < b.t end)
							faceSizes[chKey] = list
						end
					end
				end

				local chKfs, chTfs = {}, {}
				local allCh = {}
				for k in pairs(faceTex) do allCh[k] = true end
				for k in pairs(faceTrans) do allCh[k] = true end
				for k in pairs(faceCFs) do allCh[k] = true end
				for k in pairs(faceSizes) do allCh[k] = true end
				for chKey in pairs(allCh) do
					if faceTex[chKey] or faceTrans[chKey] then
						chKfs[chKey] = combineTexAndTrans(faceTex[chKey], faceTrans[chKey], moonFps)
					end
					if faceCFs[chKey] or faceSizes[chKey] then
						chTfs[chKey] = combineJointAndSize(head, faceCFs[chKey], faceSizes[chKey])
					end
				end

				local payload, totalK = buildFacePayloadFromExtracted("MoonAnimator2:" .. saveVal.Name, moonFps, maxSec, chKfs, chTfs)
				local bodyKfs = buildBodyKfsFromTracks(rigModel, bodyTracks, saveVal.Name .. "_Body")
				local customName = cutsceneNameInput.Text
				local packName = sanitizeSavePackName((customName and customName:match("%S")) and customName or ("Moon_" .. saveVal.Name), "MoonCutscene")
				C.writeCutscenePack(packName, payload, bodyKfs, "Moon Save: " .. saveVal.Name, totalK, nil)
				if bodyKfs then bodyKfs:Destroy() end
			end)
		end)
	end

	-- 2) PHASE ANIMATOR SAVE -> CUTSCENE PACK
	if phaseUI.bakeBtn then
		phaseUI.bakeBtn.MouseButton1Click:Connect(function()
			C.runSafe("PhaseBakePack", function()
				stopPreview(true)
				phaseUI.refreshSaves(phaseUI.getSelectedSave())
				local saveFolder = phaseUI.getSelectedSave()
				if not saveFolder then
					setStatus(L("err_phase_none"), C.amber)
					return
				end

				-- Read PhaseCompactV2 (single / DataChunks / Journal)
				local targetCont = saveFolder
				local dVal = saveFolder:FindFirstChild("Data")
				if dVal and dVal:IsA("StringValue") and dVal.Value == "__PHASE_ANIMATOR_SAVE_JOURNAL_V1__" then
					local jf = saveFolder:FindFirstChild("_PhaseSaveJournalV1")
					local activeName = tostring(saveFolder:GetAttribute("PhaseAnimatorActiveRevision") or "")
					local rev = (jf and activeName ~= "") and jf:FindFirstChild(activeName) or nil
					if rev then targetCont = rev; dVal = rev:FindFirstChild("Data") end
				end
				if not dVal or not dVal:IsA("StringValue") then
					setStatus(string.format(L("err_phase_decode"), "Missing Data"), C.red)
					return
				end
				local rawStr = dVal.Value
				if rawStr == "__PHASE_ANIMATOR_CHUNKED_V2__" or dVal:GetAttribute("Chunked") == true then
					local cf = targetCont:FindFirstChild("DataChunks")
					if not cf then
						setStatus(string.format(L("err_phase_decode"), "Missing DataChunks"), C.red)
						return
					end
					local chunkList = {}
					for _, sv in ipairs(cf:GetChildren()) do
						if sv:IsA("StringValue") then
							table.insert(chunkList, { idx = tonumber(sv.Name) or 0, val = sv.Value })
						end
					end
					table.sort(chunkList, function(a, b) return a.idx < b.idx end)
					local buf = {}
					for _, c in ipairs(chunkList) do table.insert(buf, c.val) end
					rawStr = table.concat(buf)
				end
				local okDec, pDoc = pcall(HttpService.JSONDecode, HttpService, rawStr)
				if not okDec or type(pDoc) ~= "table" or type(pDoc.t) ~= "table" then
					setStatus(string.format(L("err_phase_decode"), tostring(pDoc)), C.red)
					return
				end

				-- Build PhaseRefLedger lookup (token -> {inst, name, parentName})
				local refMap = {}
				local ledger = targetCont:FindFirstChild("PhaseRefLedger") or saveFolder:FindFirstChild("PhaseRefLedger")
				local rigModel = nil
				if ledger then
					for _, ov in ipairs(ledger:GetChildren()) do
						if ov:IsA("ObjectValue") then
							local inst = ov.Value
							local disp = tostring(ov:GetAttribute("DisplayName") or (inst and inst.Name) or "")
							local pName = (inst and inst.Parent) and inst.Parent.Name or ""
							local info = { inst = inst, name = disp, parentName = pName }
							refMap[ov.Name] = info
							refMap["phase-ref:" .. ov.Name] = info
							if not rigModel and inst and inst:IsA("Model") and inst:FindFirstChild("Head") then
								rigModel = inst
							end
						end
					end
				end
				if not rigModel then local _, selRig = findHeadFromSelection(); rigModel = selRig end
				local head = rigModel and rigModel:FindFirstChild("Head")

				local phaseFps = tonumber(pDoc.f) or 60
				if phaseFps <= 0 then phaseFps = 60 end
				local maxSec = (tonumber(pDoc.d) or 0) / phaseFps

				local function decodePhaseCF(enc)
					if enc == "i" or enc == nil then return CFrame.identity end
					if type(enc) == "table" then
						if enc[1] == "c" and #enc >= 13 then
							return CFrame.new(enc[2], enc[3], enc[4], enc[5], enc[6], enc[7], enc[8], enc[9], enc[10], enc[11], enc[12], enc[13])
						elseif #enc == 12 then
							return CFrame.new(enc[1], enc[2], enc[3], enc[4], enc[5], enc[6], enc[7], enc[8], enc[9], enc[10], enc[11], enc[12])
						end
					end
					return CFrame.identity
				end

				local bodyTracks = {}
				local faceCFs, faceSizes, faceTex, faceTrans = {}, {}, {}, {}

				for _, tr in ipairs(pDoc.t) do
					local tt = tr[1]
					if tt == "J" and type(tr[7]) == "table" then
						-- Phase J track: [1]="J", [2]=rigIdx, [3]=motorName, [4]=part1Name, [5]=part0Name, [7]=keys
						local partName = tostring(tr[4] or tr[3] or "")
						local list = {}
						local curF = 0
						for _, k in ipairs(tr[7]) do
							curF += (tonumber(k[1]) or 0)
							local tSec = curF / phaseFps
							if tSec > maxSec then maxSec = tSec end
							table.insert(list, { t = tSec, cf = decodePhaseCF(k[2]) })
						end
						local chKey = mapPartOrDecalToChannel(partName, "")
						if chKey then
							faceCFs[chKey] = list
						elseif not FACE_ONLY_PARTS[partName] and #list > 0 then
							bodyTracks[partName] = list
						end
					elseif tt == "P" and type(tr[6]) == "table" and #tr[6] > 0 then
						local refKey = tostring(tr[2] or "")
						local refInfo = refMap[refKey] or refMap[refKey:gsub("^phase%-ref:", "")]
						local propName = tostring(tr[3] or "")
						if refInfo then
							if propName == "Size" then
								local chKey = mapPartOrDecalToChannel(refInfo.name, "")
								if chKey then
									local list = {}
									local curF = 0
									for _, k in ipairs(tr[6]) do
										curF += (tonumber(k[1]) or 0)
										local v = k[2]
										if type(v) == "table" and v[1] == "v" then
											local tSec = curF / phaseFps
											if tSec > maxSec then maxSec = tSec end
											table.insert(list, { t = tSec, v = Vector3.new(v[2] or 1, v[3] or 1, v[4] or 0.001) })
										end
									end
									faceSizes[chKey] = list
								end
							elseif propName == "Texture" or propName == "Image" then
								local chKey = mapPartOrDecalToChannel(refInfo.parentName, refInfo.name)
								if chKey then
									local list = {}
									local curF = 0
									for _, k in ipairs(tr[6]) do
										curF += (tonumber(k[1]) or 0)
										local v = k[2]
										local sVal = (type(v) == "table" and v[1] == "s") and tostring(v[2] or "") or tostring(v or "")
										local tSec = curF / phaseFps
										if tSec > maxSec then maxSec = tSec end
										table.insert(list, { t = tSec, v = sVal })
									end
									faceTex[chKey] = list
								end
							elseif propName == "Transparency" or propName == "ImageTransparency" then
								local chKey = mapPartOrDecalToChannel(refInfo.parentName, refInfo.name)
								if chKey then
									local list = {}
									local curF = 0
									for _, k in ipairs(tr[6]) do
										curF += (tonumber(k[1]) or 0)
										local v = k[2]
										local nVal = (type(v) == "table" and v[1] == "n") and (tonumber(v[2]) or 0) or (tonumber(v) or 0)
										local tSec = curF / phaseFps
										if tSec > maxSec then maxSec = tSec end
										table.insert(list, { t = tSec, v = nVal })
									end
									faceTrans[chKey] = list
								end
							end
						end
					end
				end

				local chKfs, chTfs = {}, {}
				local allCh = {}
				for k in pairs(faceTex) do allCh[k] = true end
				for k in pairs(faceTrans) do allCh[k] = true end
				for k in pairs(faceCFs) do allCh[k] = true end
				for k in pairs(faceSizes) do allCh[k] = true end
				for chKey in pairs(allCh) do
					if faceTex[chKey] or faceTrans[chKey] then
						chKfs[chKey] = combineTexAndTrans(faceTex[chKey], faceTrans[chKey], phaseFps)
					end
					if faceCFs[chKey] or faceSizes[chKey] then
						chTfs[chKey] = combineJointAndSize(head, faceCFs[chKey], faceSizes[chKey])
					end
				end

				local payload, totalK = buildFacePayloadFromExtracted("PhaseAnimator:" .. saveFolder.Name, phaseFps, maxSec, chKfs, chTfs)
				local bodyKfs = buildBodyKfsFromTracks(rigModel, bodyTracks, saveFolder.Name .. "_Body")
				local customName = cutsceneNameInput.Text
				local packName = sanitizeSavePackName((customName and customName:match("%S")) and customName or ("Phase_" .. saveFolder.Name), "PhaseCutscene")
				C.writeCutscenePack(packName, payload, bodyKfs, "Phase Save: " .. saveFolder.Name, totalK, nil)
				if bodyKfs then bodyKfs:Destroy() end
			end)
		end)
	end
end

-- === KANIR LIVE STUDIO BRIDGE HANDLERS (127.0.0.1:28766) ===
do
	local lb = C.liveBridge
	if lb then
		local function httpGetJson(endpoint)
			local okReq, res = pcall(function()
				return HttpService:RequestAsync({
					Url = lb.url .. endpoint,
					Method = "GET",
				})
			end)
			if not okReq then
				return nil, tostring(res)
			end
			if not res.Success then
				return nil, string.format("HTTP %d: %s", tonumber(res.StatusCode) or 0, tostring(res.Body or res.StatusMessage or ""))
			end
			local okDec, parsed = pcall(function() return HttpService:JSONDecode(res.Body) end)
			if not okDec or type(parsed) ~= "table" then
				return nil, "Invalid JSON response"
			end
			if parsed.ok == false then
				return nil, tostring(parsed.error or "Bridge returned error")
			end
			return parsed, nil
		end

		lb.checkBtn.MouseButton1Click:Connect(function()
			C.runSafe("LiveBridge", function()
				local data, err = httpGetJson("/health")
				if not data then
					warn("[KanirFace -> LiveBridge] HEALTH ERR: " .. tostring(err))
					lb.statusLbl.Text = "🔴 " .. L("lb_err_conn")
					lb.statusLbl.TextColor3 = C.amber
					setStatus(L("lb_err_conn") .. " (" .. tostring(err) .. ")", C.amber)
					return
				end
				local rigLabel = (data.owner ~= "" and data.owner) or (data.head ~= "" and data.head) or "No Rig"
				local rbxmBadge = data.rbxmonkey_installed and "✓" or "✗"
				local msg = string.format(L("lb_ok_health"), rigLabel, tonumber(data.fps) or 30, tonumber(data.frame_start) or 1, tonumber(data.frame_end) or 1, rbxmBadge)
				lb.statusLbl.Text = msg
				lb.statusLbl.TextColor3 = C.green
				print(string.format("[KanirFace -> LiveBridge] HEALTH OK: ver=%s rig=%s fps=%s rbxmonkey=%s", tostring(data.version), rigLabel, tostring(data.fps), tostring(data.rbxmonkey_installed)))
				setStatus(msg, C.green)
			end)
		end)

		local function doPullFace(targetFps)
			local qs = (targetFps and tonumber(targetFps)) and ("?target_fps=" .. tostring(targetFps)) or ""
			lb.statusLbl.Text = targetFps and string.format("⏳ Pulling Face (%g FPS) from Blender...", tonumber(targetFps)) or "⏳ Pulling Face JSON from Blender..."
			lb.statusLbl.TextColor3 = C.amber
			local data, err = httpGetJson("/pull_face" .. qs)
			if not data or type(data.face_json) ~= "string" then
				warn("[KanirFace -> LiveBridge] PULL_FACE ERR: " .. tostring(err))
				lb.statusLbl.Text = "🔴 " .. L("lb_err_conn")
				lb.statusLbl.TextColor3 = C.red
				setStatus(L("lb_err_conn") .. " (" .. tostring(err) .. ")", C.red)
				return false, err
			end
			if not C.livePulledLabel then
				C.prePullJsonBackup = jsonInput.Text or ""
			end
			C.activeSavedPackName = nil
			C.savedPackJsonBackup = nil
			local rigLabel = (data.owner ~= "" and data.owner) or (data.head ~= "" and data.head) or "Rig"
			C.livePulledMode = "face"
			C.livePulledLabel = "Pulled Face: " .. tostring(rigLabel)
			jsonInput.Text = data.face_json
			updateLiveJsonFeedback()
			local msg = string.format(L("lb_ok_pull"), rigLabel, tonumber(data.fps) or 30, #data.face_json)
			lb.statusLbl.Text = "🟢 " .. msg
			lb.statusLbl.TextColor3 = C.green
			print(string.format("[KanirFace -> LiveBridge] PULL_FACE OK: rig=%s fps=%s resampled=%s bytes=%d", rigLabel, tostring(data.fps), tostring(data.resampled), #data.face_json))
			setStatus(msg, C.green)
			return true, nil
		end

		lb.pullBtn.MouseButton1Click:Connect(function()
			C.runSafe("LiveBridge", function()
				doPullFace(nil)
			end)
		end)

		local function mapEasingStyle(s)
			if type(s) == "string" then
				local okE, val = pcall(function() return Enum.PoseEasingStyle[s] end)
				if okE and val then return val end
			end
			return Enum.PoseEasingStyle.Linear
		end

		local function mapEasingDir(d)
			if type(d) == "string" then
				local okD, val = pcall(function() return Enum.PoseEasingDirection[d] end)
				if okD and val then return val end
			end
			return Enum.PoseEasingDirection.Out
		end

		local function buildKfsFromRBXMonkey(rigModel, bodyData, seqName)
			local parentOf = {}
			local partNames = {}
			for _, desc in ipairs(rigModel:GetDescendants()) do
				if desc:IsA("Motor6D") and desc.Part0 and desc.Part1 then
					parentOf[desc.Part1.Name] = desc.Part0.Name
					partNames[desc.Part0.Name] = true
					partNames[desc.Part1.Name] = true
				end
			end
			local rootName = "HumanoidRootPart"
			if not partNames[rootName] then
				local pp = rigModel.PrimaryPart
				if pp then rootName = pp.Name end
			end

			local kfs = Instance.new("KeyframeSequence")
			kfs.Name = seqName or "KanirBridge_LiveBody"
			kfs.Loop = true
			kfs.Priority = Enum.AnimationPriority.Action

			local rawKfs = (type(bodyData) == "table" and type(bodyData.kfs) == "table") and bodyData.kfs or {}
			for _, kfEntry in ipairs(rawKfs) do
				local kf = Instance.new("Keyframe")
				kf.Name = "Keyframe"
				kf.Time = tonumber(kfEntry.t) or 0
				kf.Parent = kfs

				local poseMap = {}
				local function getOrCreatePose(boneName)
					if poseMap[boneName] then return poseMap[boneName] end
					local p = Instance.new("Pose")
					p.Name = boneName
					p.Weight = 0
					p.CFrame = CFrame.new()
					poseMap[boneName] = p
					if boneName == rootName or not parentOf[boneName] then
						p.Parent = kf
					else
						local parPose = getOrCreatePose(parentOf[boneName])
						p.Parent = parPose
					end
					return p
				end

				local kfDict = type(kfEntry.kf) == "table" and kfEntry.kf or {}
				for boneName, entry in pairs(kfDict) do
					if partNames[boneName] and type(entry) == "table" and type(entry[1]) == "table" and #entry[1] >= 12 then
						local cfArr = entry[1]
						local p = getOrCreatePose(boneName)
						p.CFrame = CFrame.new(
							cfArr[1], cfArr[2], cfArr[3],
							cfArr[4], cfArr[5], cfArr[6],
							cfArr[7], cfArr[8], cfArr[9],
							cfArr[10], cfArr[11], cfArr[12]
						)
						p.EasingStyle = mapEasingStyle(entry[2])
						p.EasingDirection = mapEasingDir(entry[3])
						p.Weight = 1
					end
				end
			end

			local savesFolder = rigModel:FindFirstChild("AnimSaves")
			if not savesFolder then
				savesFolder = Instance.new("ObjectValue")
				savesFolder.Name = "AnimSaves"
				savesFolder.Parent = rigModel
			end
			local old = savesFolder:FindFirstChild(kfs.Name)
			if old then old:Destroy() end
			kfs.Parent = savesFolder
			return kfs
		end

		-- Shared helper for Phase 3: extract non-face body Pose tracks from any KeyframeSequence
		local FACE_LAYER_PARTS = {
			RBXFullFacePart = true, RBXEyePart = true, RBXLeftEyePart = true, RBXRightEyePart = true,
			RBXPupilPart = true, RBXLeftPupilPart = true, RBXRightPupilPart = true, RBXMouthPart = true,
			RBXExtraPart = true, RBXExtraPart_2 = true, RBXExtraPart_3 = true, RBXExtraPart_4 = true,
			RBXExtraPart_5 = true, RBXExtraPart_6 = true, RBXExtraPart_7 = true, RBXExtraPart_8 = true,
		}
		C.extractBodyPoseTracks = function(kfsObj)
			local tracks = {}
			local boneCount = 0
			local maxT = 0
			if not kfsObj or not kfsObj:IsA("KeyframeSequence") then return tracks, 0, 0 end
			local kfArr = kfsObj:GetKeyframes()
			table.sort(kfArr, function(a, b) return a.Time < b.Time end)
			for _, kf in ipairs(kfArr) do
				if kf.Time > maxT then maxT = kf.Time end
				for _, d in ipairs(kf:GetDescendants()) do
					if d:IsA("Pose") and d.Weight > 0 and not FACE_LAYER_PARTS[d.Name] then
						if not tracks[d.Name] then
							tracks[d.Name] = {}
							boneCount += 1
						end
						table.insert(tracks[d.Name], {
							t = kf.Time,
							cf = d.CFrame,
							style = d.EasingStyle,
							dir = d.EasingDirection,
						})
					end
				end
			end
			return tracks, boneCount, maxT
		end

		local function doPullBodyFace(targetFps)
			local head, rigModel = findHeadFromSelection()
			if not head or not rigModel then
				-- Fallback: if no rig is selected during FPS re-pull, try boundBodyKfs's parent rig
				if boundBodyKfs and boundBodyKfs.Parent and boundBodyKfs.Parent.Parent and boundBodyKfs.Parent.Parent:IsA("Model") then
					rigModel = boundBodyKfs.Parent.Parent
					head = rigModel:FindFirstChild("Head")
				end
			end
			if not head or not rigModel then
				setStatus(L("err_no_head"), C.red)
				return false, L("err_no_head")
			end
			local qs = (targetFps and tonumber(targetFps)) and ("?target_fps=" .. tostring(targetFps)) or ""
			local waitTxt = targetFps and string.format("⏳ Pulling Body + Face (%g FPS) from Blender...", tonumber(targetFps)) or "⏳ Pulling Body + Face from Blender (RBXMonkey)..."
			lb.statusLbl.Text = waitTxt
			lb.statusLbl.TextColor3 = C.amber
			setStatus(waitTxt, C.amber)

			local data, err = httpGetJson("/pull_body_face" .. qs)
			if not data or type(data.body) ~= "table" then
				warn("[KanirFace -> LiveBridge] PULL_BODY_FACE ERR: " .. tostring(err))
				lb.statusLbl.Text = "🔴 " .. tostring(err or L("lb_err_conn"))
				lb.statusLbl.TextColor3 = C.red
				setStatus("Live Bridge: " .. tostring(err or L("lb_err_conn")), C.red)
				return false, err
			end

			local bodyKfs = buildKfsFromRBXMonkey(rigModel, data.body, "KanirBridge_LiveBody")
			boundBodyKfs = bodyKfs
			updateBoundKfsLabel()
			C.includeBodyInInject = true
			if C.refreshBodyInjectToggleUI then C.refreshBodyInjectToggleUI() end

			local armLabel = tostring(data.armature or data.owner or rigModel.Name)
			if not C.livePulledLabel then
				C.prePullJsonBackup = jsonInput.Text or ""
			end
			C.livePulledMode = "body_face"
			C.livePulledLabel = "Pulled Body+Face: " .. armLabel

			local faceData = nil
			if type(data.face_json) == "string" and #data.face_json > 2 then
				C.activeSavedPackName = nil
				C.savedPackJsonBackup = nil
				jsonInput.Text = data.face_json
				updateLiveJsonFeedback()
				faceData = loadFaceData()
				if faceData and ensurePluginExtraLayersFromData then
					ensurePluginExtraLayersFromData(head, faceData)
				end
			else
				updateLiveJsonFeedback()
			end

			local kfCnt = tonumber(data.body_kf_count) or #bodyKfs:GetKeyframes()
			local durSec = tonumber(data.duration_sec) or 0
			local msg = string.format(L("lb_ok_pull_both"), armLabel, kfCnt, durSec)
			lb.statusLbl.Text = "🟢 " .. msg
			lb.statusLbl.TextColor3 = C.green
			print(string.format("[KanirFace -> LiveBridge] PULL_BODY_FACE OK: arm=%s body_kfs=%d dur=%.3fs fps=%s resampled=%s face_bytes=%d", armLabel, kfCnt, durSec, tostring(data.fps), tostring(data.resampled), type(data.face_json) == "string" and #data.face_json or 0))
			setStatus(msg, C.green)
			return true, nil
		end

		lb.pull = function(mode, targetFps)
			if mode == "body_face" then
				return doPullBodyFace(targetFps)
			else
				return doPullFace(targetFps)
			end
		end

		if lb.pullBothBtn then
			lb.pullBothBtn.MouseButton1Click:Connect(function()
				C.runSafe("LiveBridge", function()
					doPullBodyFace(nil)
				end)
			end)
		end
	end
end

setupRigBtn.MouseButton1Click:Connect(function()
	setupSelectedRig()
	updateLiveRigFeedback()
end)

local function samplePoseTrack(track, t)
	if not track or #track == 0 then return nil end
	if t <= track[1].t then return track[1].cf end
	local last = track[#track]
	if t >= last.t then return last.cf end
	for i = 1, #track - 1 do
		local a, b = track[i], track[i + 1]
		if t >= a.t and t <= b.t then
			local alpha = (t - a.t) / math.max(b.t - a.t, 1e-5)
			return a.cf:Lerp(b.cf, alpha)
		end
	end
	return last.cf
end

local function sampleMarkerTrack(track, t)
	if not track or #track == 0 then return nil end
	local chosen = nil
	for _, item in ipairs(track) do
		if item.t <= t + 0.0001 then chosen = item.val else break end
	end
	return chosen
end

local function applyPreviewStateAtTime(st, t)
	if not st or not st.head or not st.head.Parent then return end
	local clampedT = math.clamp(t, 0, math.max(st.duration or 0.1, 0.001))
	st.curTime = clampedT

	if st.mode == "both" and st.poseTracks and st.motorByPart1 then
		local facePartNames = { RBXFullFacePart = true, RBXEyePart = true, RBXLeftEyePart = true, RBXRightEyePart = true, RBXMouthPart = true }
		for partName, track in pairs(st.poseTracks) do
			local motor = st.motorByPart1[partName]
			if motor and savedBodyMotors[motor] then
				local skipBecauseJsonDrivesFace = (st.faceData ~= nil) and facePartNames[partName]
				if not skipBecauseJsonDrivesFace then
					local cf = samplePoseTrack(track, clampedT)
					if cf then
						motor.Transform = CFrame.new()
						motor.C0 = savedBodyMotors[motor] * cf
					end
				end
			end
		end
	end

	if st.faceData then
		applyFaceDataAtTime(st.head, st.faceData, clampedT, true)
	elseif st.mode == "both" and st.kfsHasFaceMarkers and st.markerTracks then
		local mFull = sampleMarkerTrack(st.markerTracks.FaceFull, clampedT)
		local mEye = sampleMarkerTrack(st.markerTracks.FaceEye, clampedT)
		local mMouth = sampleMarkerTrack(st.markerTracks.FaceMouth, clampedT)
		local anyActive = (mFull and mFull ~= "") or (mEye and mEye ~= "") or (mMouth and mMouth ~= "")
		if st.origDecal then
			if anyActive then
				st.origDecal.Transparency = 1
			else
				st.origDecal.Texture = st.origTex or ""
				st.origDecal.Transparency = 0
			end
		end
		for _, pair in ipairs({
			{"RBXFullFaceDecal", "RBXFullFacePart", mFull},
			{"RBXEyeDecal", "RBXEyePart", mEye},
			{"RBXMouthDecal", "RBXMouthPart", mMouth},
		}) do
			local dec
			if isPluginCleanDecalMode(st.head) then
				dec = st.head:FindFirstChild(pair[1])
			else
				local fp = findPluginLayerPart(st.head, pair[2])
				dec = fp and fp:FindFirstChildOfClass("Decal")
			end
			if dec then
				dec.Texture = pair[3] or ""
				dec.Transparency = (pair[3] and pair[3] ~= "") and 0 or 1
			end
		end
	end

	updateScrubberUI(clampedT, st.duration, st.fps, st.frameStart, st.paused)
end

local function startPreviewHeartbeat(st)
	if previewConn then
		previewConn:Disconnect()
		previewConn = nil
	end
	previewState = st
	previewHead = st.head
	applyPreviewStateAtTime(st, st.curTime or 0)

	previewConn = RunService.Heartbeat:Connect(function(dt)
		if not previewState or not previewState.head or not previewState.head.Parent then
			stopPreview()
			return
		end
		if previewState.mode == "both" and previewState.rigModel and not previewState.rigModel.Parent then
			stopPreview()
			return
		end
		if previewState.paused then
			return
		end
		local dur = math.max(previewState.duration or 0.1, 0.05)
		local nextT = (previewState.curTime + dt) % dur
		applyPreviewStateAtTime(previewState, nextT)
	end)
end

local function ensureScrubSession()
	if previewState and previewState.head and previewState.head.Parent then
		return previewState
	end
	local head = findHeadFromSelection()
	if not head then
		setStatus(L("err_no_head"), C.red)
		return nil
	end
	head = setupSelectedRig(head:GetAttribute("FaceAnim_SetupMode") or selectedSetupMode)
	if not head then return nil end
	local data = loadFaceData()
	if not data then
		setStatus(L("err_json"), C.red)
		return nil
	end
	if ensurePluginExtraLayersFromData then
		ensurePluginExtraLayersFromData(head, data)
	end
	preloadFaceDataInStudio(data)
	local st = {
		mode = "face",
		head = head,
		faceData = data,
		duration = math.max(tonumber(data.duration_sec) or 3.0, 0.1),
		fps = tonumber(data.fps) or 30,
		frameStart = tonumber(data.frame_start) or 1,
		curTime = 0,
		paused = true,
	}
	startPreviewHeartbeat(st)
	return st
end

local function scrubToTimePaused(targetT)
	local st = ensureScrubSession()
	if not st then return end
	st.paused = true
	applyPreviewStateAtTime(st, targetT)
	local curF = math.floor(st.curTime * (st.fps or 30) + 0.5) + (st.frameStart or 1)
	setStatus(string.format(L("scrub_paused"), st.curTime, st.duration, curF), C.amber)
end

local isScrubDragging = false
local function scrubFromScreenX(screenX)
	local absPos = scrubTrack.AbsolutePosition.X
	local absSize = math.max(scrubTrack.AbsoluteSize.X, 1)
	local ratio = math.clamp((screenX - absPos) / absSize, 0, 1)
	local st = ensureScrubSession()
	if not st then return end
	scrubToTimePaused(ratio * st.duration)
end

scrubTrack.InputBegan:Connect(function(input)
	if input.UserInputType == Enum.UserInputType.MouseButton1 or input.UserInputType == Enum.UserInputType.Touch then
		isScrubDragging = true
		scrubFromScreenX(input.Position.X)
	end
end)

scrubTrack.InputChanged:Connect(function(input)
	if isScrubDragging and (input.UserInputType == Enum.UserInputType.MouseMovement or input.UserInputType == Enum.UserInputType.Touch) then
		scrubFromScreenX(input.Position.X)
	end
end)

scrubTrack.InputEnded:Connect(function(input)
	if input.UserInputType == Enum.UserInputType.MouseButton1 or input.UserInputType == Enum.UserInputType.Touch then
		isScrubDragging = false
	end
end)

scrubStartBtn.MouseButton1Click:Connect(function()
	scrubToTimePaused(0)
end)

scrubPrevBtn.MouseButton1Click:Connect(function()
	local st = ensureScrubSession()
	if not st then return end
	local step = 1 / math.max(st.fps or 30, 1)
	scrubToTimePaused(math.max(0, st.curTime - step))
end)

scrubNextBtn.MouseButton1Click:Connect(function()
	local st = ensureScrubSession()
	if not st then return end
	local step = 1 / math.max(st.fps or 30, 1)
	scrubToTimePaused(math.min(st.duration, st.curTime + step))
end)

scrubPauseBtn.MouseButton1Click:Connect(function()
	local st = ensureScrubSession()
	if not st then return end
	st.paused = not st.paused
	updateScrubberUI(st.curTime, st.duration, st.fps, st.frameStart, st.paused)
	if st.paused then
		local curF = math.floor(st.curTime * (st.fps or 30) + 0.5) + (st.frameStart or 1)
		setStatus(string.format(L("scrub_paused"), st.curTime, st.duration, curF), C.amber)
	else
		setStatus(string.format(L("playing"), tostring(st.faceData and st.faceData.mode or "BOTH"), (st.faceData and st.faceData.limit_enabled) and "ON" or "360", st.duration), C.green)
	end
end)

loadJsonFileBtn.MouseButton1Click:Connect(function()
	local okPick, file = pcall(function()
		return StudioService:PromptImportFile({"json"})
	end)
	if not okPick or not file then return end
	local okRead, raw = pcall(function()
		return file:GetBinaryContents()
	end)
	if not okRead or type(raw) ~= "string" or raw == "" then
		setStatus(L("err_json"), C.red)
		return
	end
	local okDec, decoded = pcall(function()
		return HttpService:JSONDecode(raw)
	end)
	if not okDec or type(decoded) ~= "table" then
		setStatus(L("err_json"), C.red)
		return
	end
	loadedFileData = decoded
	loadedFileRaw = raw
	local kb = #raw / 1024
	local dur = tonumber(decoded.duration_sec) or 0
	local frames = tonumber(decoded.duration_ticks) or math.floor(dur * (tonumber(decoded.fps) or 30))
	loadedFileTag = string.format("-- [FILE] %s (%.1f KB · %.2fs · %d frames) --", file.Name, kb, dur, frames)
	jsonInput.Text = loadedFileTag
	updateScrubberUI(0, dur, tonumber(decoded.fps) or 30, tonumber(decoded.frame_start) or 1, true)
	if tryAutoSyncExtraLayersFromJson then
		tryAutoSyncExtraLayersFromJson(decoded)
	end
	setStatus(string.format(L("json_loaded_file"), file.Name, kb, dur, frames), C.green)
end)

local function validateRigForFaceData(head, data)
	if not head or not head.Parent then
		return false, L("err_no_head")
	end
	local setupMode = head:GetAttribute("FaceAnim_SetupMode")
	if not setupMode then
		return false, L("err_rig_not_setup")
	end
	if type(data) ~= "table" then
		return true, nil
	end
	local hasDualEyes = (type(data.left_eye_keyframes) == "table" and #data.left_eye_keyframes > 0)
		or (type(data.right_eye_keyframes) == "table" and #data.right_eye_keyframes > 0)
		or (type(data.left_eye_motion) == "table" and #data.left_eye_motion > 0)
		or (type(data.right_eye_motion) == "table" and #data.right_eye_motion > 0)
	local hasEye = (type(data.eye_keyframes) == "table" and #data.eye_keyframes > 0)
		or (type(data.eyes) == "table" and #data.eyes > 0)
		or (type(data.eye_motion) == "table" and #data.eye_motion > 0)
	local hasMouth = (type(data.mouth_keyframes) == "table" and #data.mouth_keyframes > 0)
		or (type(data.mouth) == "table" and #data.mouth > 0)
		or (type(data.mouth_motion) == "table" and #data.mouth_motion > 0)
	local hasFull = (type(data.face_keyframes) == "table" and #data.face_keyframes > 0)
		or (type(data.faces) == "table" and #data.faces > 0)

	if setupMode == "CLEAN_DECAL" then
		if hasDualEyes then
			return false, L("err_rig_need_motor")
		end
		if hasEye and not head:FindFirstChild("RBXEyeDecal") then
			return false, L("err_rig_missing_eye")
		end
		if hasMouth and not head:FindFirstChild("RBXMouthDecal") then
			return false, L("err_rig_missing_mouth")
		end
		if hasFull and not head:FindFirstChild("RBXFullFaceDecal") then
			return false, L("err_rig_missing_face")
		end
		return true, nil
	else
		if hasDualEyes and (not findPluginLayerPart(head, "RBXLeftEyePart") or not findPluginLayerPart(head, "RBXRightEyePart")) then
			if findPluginLayerPart(head, "RBXEyePart") then
				ensurePluginMotorDecalLayer(head, "RBXLeftEyePart", "LeftEyeMotor", 0.019)
				ensurePluginMotorDecalLayer(head, "RBXRightEyePart", "RightEyeMotor", 0.020)
			else
				return false, L("err_rig_missing_eye")
			end
		end
		if hasEye and not findPluginLayerPart(head, "RBXEyePart") then
			return false, L("err_rig_missing_eye")
		end
		if hasMouth and not findPluginLayerPart(head, "RBXMouthPart") then
			return false, L("err_rig_missing_mouth")
		end
		if hasFull and not findPluginLayerPart(head, "RBXFullFacePart") then
			return false, L("err_rig_missing_face")
		end
		return true, nil
	end
end

local function resetSelectedRigAndFace()
	stopPreview()
	local head, rigModel = findHeadFromSelection()
	if not head then
		setStatus(L("err_no_head"), C.red)
		return
	end
	-- Reset all face decals & face layer Motor6Ds + Part sizes
	local origTex = head:GetAttribute("FaceAnim_OrigTexture") or head:GetAttribute("FaceAnim_OrigTex")
	local origDecal = findOriginalFaceDecal(head)
	if origDecal and origDecal:IsA("Decal") then
		if origTex and origTex ~= "" then origDecal.Texture = origTex end
		origDecal.Transparency = 0
	end
	for _, dName in ipairs({"RBXFullFaceDecal", "RBXEyeDecal", "RBXLeftEyeDecal", "RBXRightEyeDecal", "RBXMouthDecal"}) do
		local d = head:FindFirstChild(dName)
		if d and d:IsA("Decal") then
			d.Texture = ""
			d.Transparency = 1
		end
	end
	local rMesh = head:FindFirstChildOfClass("SpecialMesh")
	local rBaseW = (rMesh and (head.Size.Z * rMesh.Scale.X) or head.Size.X) * 0.81
	local rBaseH = head.Size.Y * ((rMesh and rMesh.Scale.Y) or 1.0) * 0.81
	for _, pair in ipairs({
		{"RBXFullFacePart", "FullFaceMotor"},
		{"RBXEyePart", "EyeMotor"},
		{"RBXLeftEyePart", "LeftEyeMotor"},
		{"RBXRightEyePart", "RightEyeMotor"},
		{"RBXPupilPart", "PupilMotor"},
		{"RBXLeftPupilPart", "LeftPupilMotor"},
		{"RBXRightPupilPart", "RightPupilMotor"},
		{"RBXMouthPart", "MouthMotor"},
		{"RBXExtraPart", "ExtraMotor"},
		{"RBXExtraPart_2", "ExtraMotor_2"},
		{"RBXExtraPart_3", "ExtraMotor_3"},
		{"RBXExtraPart_4", "ExtraMotor_4"},
		{"RBXExtraPart_5", "ExtraMotor_5"},
		{"RBXExtraPart_6", "ExtraMotor_6"},
		{"RBXExtraPart_7", "ExtraMotor_7"},
		{"RBXExtraPart_8", "ExtraMotor_8"},
	}) do
		local fp = findPluginLayerPart(head, pair[1])
		if fp and fp:IsA("BasePart") then
			fp.Size = Vector3.new(rBaseW, rBaseH, 0.001)
			local fd = fp:FindFirstChildOfClass("Decal")
			if fd and fd:IsA("Decal") then
				fd.Texture = ""
				fd.Transparency = 1
			end
			for _, gName in ipairs({"FaceLayerGui", "PupilGui"}) do
				local g = fp:FindFirstChild(gName)
				if g and g:IsA("SurfaceGui") then
					g.Enabled = false
					local img = g:FindFirstChildOfClass("ImageLabel")
					if img then img.Image = "" end
				end
			end
		end
		local m = head:FindFirstChild(pair[2])
		if m and m:IsA("Motor6D") then
			m.Transform = CFrame.new()
			local baseC0 = m:GetAttribute("BaseC0")
			m.C0 = (typeof(baseC0) == "CFrame") and baseC0 or CFrame.new()
		end
	end
	-- Stop any active Animator tracks & reset all body Motor6D Transforms on the entire rig
	local targetModel = rigModel or head.Parent
	if targetModel then
		for _, desc in ipairs(targetModel:GetDescendants()) do
			if desc:IsA("Animator") then
				pcall(function()
					for _, trk in ipairs(desc:GetPlayingAnimationTracks()) do
						trk:Stop(0)
					end
				end)
			end
		end
		for _, desc in ipairs(targetModel:GetDescendants()) do
			if desc:IsA("Motor6D") then
				desc.Transform = CFrame.new()
				local origC0 = desc:GetAttribute("FaceAnim_BaseC0")
				if typeof(origC0) == "CFrame" then
					desc.C0 = origC0
				end
			end
		end
	end
	setStatus(L("ok_reset_rig"), C.green)
end

resetRigBtn.MouseButton1Click:Connect(resetSelectedRigAndFace)

playBtn.MouseButton1Click:Connect(function()
	-- 2nd click while preloading -> skip preload wait and play immediately!
	if isPreloadingFaces and pendingPreviewLaunch then
		local launch = pendingPreviewLaunch
		cancelActivePreload()
		setStatus(L("preload_skipped"), C.green)
		launch({}, true)
		return
	end

	-- If Body + Face was pulled via Live Bridge, clicking main Preview plays both Body + Face together!
	if C.livePulledMode == "body_face" and boundBodyKfs and boundBodyKfs.Parent and C.triggerCombinedPreview then
		C.triggerCombinedPreview()
		return
	end

	stopPreview(true)
	local head = findHeadFromSelection()
	if not head then
		setStatus(L("err_no_head"), C.red)
		return
	end

	local data = loadFaceData()
	if not data then
		setStatus(L("err_json"), C.red)
		return
	end
	if ensurePluginExtraLayersFromData then
		ensurePluginExtraLayersFromData(head, data)
	end

	local okRig, rigErr = validateRigForFaceData(head, data)
	if not okRig then
		setStatus(rigErr, C.red)
		return
	end

	local function startFaceNow(failedIds, wasSkipped)
		if not head or not head.Parent then return end
		local lim = (data.limit_enabled == true)
		local duration = math.max(tonumber(data.duration_sec) or 3.0, 0.1)
		if failedIds and #failedIds > 0 then
			setStatus(string.format(L("preload_partial_warn"), #failedIds, table.concat(failedIds, ", ")), C.red)
		elseif not wasSkipped then
			setStatus(string.format(L("playing"), tostring(data.mode), lim and "ON" or "360", duration), C.green)
		end
		startPreviewHeartbeat({
			mode = "face",
			head = head,
			faceData = data,
			duration = duration,
			fps = tonumber(data.fps) or 30,
			frameStart = tonumber(data.frame_start) or 1,
			curTime = 0,
			paused = false,
		})
	end

	preloadFaceDataAsync(data, startFaceNow)
end)

stopBtn.MouseButton1Click:Connect(stopPreview)
stopBothBtn.MouseButton1Click:Connect(stopPreview)

-- ============================================================================
-- CARD 3: BIND BODY KFS, COMBINED LIVE PREVIEW (BODY + FACE), AND MERGE
-- ============================================================================
bindKfsBtn.MouseButton1Click:Connect(function()
	for _, obj in ipairs(Selection:Get()) do
		if obj:IsA("KeyframeSequence") then
			boundBodyKfs = obj
			updateBoundKfsLabel()
			setStatus(string.format(L("ok_bound_kfs"), obj.Name, #obj:GetKeyframes()), C.green)
			return
		end
	end
	local _, rigModel = findHeadFromSelection()
	local autoKfs = resolveTargetBodyKfs(rigModel)
	if autoKfs then
		boundBodyKfs = autoKfs
		updateBoundKfsLabel()
		setStatus(string.format(L("ok_bound_kfs"), autoKfs.Name, #autoKfs:GetKeyframes()), C.green)
	else
		setStatus(L("err_no_kfs"), C.red)
	end
end)

C.triggerCombinedPreview = function()
	-- 2nd click while preloading -> skip preload wait and play immediately!
	if isPreloadingFaces and pendingPreviewLaunch then
		local launch = pendingPreviewLaunch
		cancelActivePreload()
		setStatus(L("preload_skipped"), C.green)
		launch({}, true)
		return
	end

	stopPreview(true)
	local head, rigModel = findHeadFromSelection()
	if not head then
		setStatus(L("err_no_head"), C.red)
		return
	end

	local bodyKfs = resolveTargetBodyKfs(rigModel)
	if not bodyKfs then
		setStatus(L("err_no_kfs"), C.red)
		return
	end

	local faceData = loadFaceData()
	if faceData then
		local okRig, rigErr = validateRigForFaceData(head, faceData)
		if not okRig then
			setStatus(rigErr, C.red)
			return
		end
	end

	local function launchCombined(failedIds, wasSkipped)
		if not head or not head.Parent or not rigModel or not rigModel.Parent then return end
		if failedIds and #failedIds > 0 then
			setStatus(string.format(L("preload_partial_warn"), #failedIds, table.concat(failedIds, ", ")), C.red)
		end

	-- Build Motor6D lookup by Part1.Name on the rig
	local motorByPart1 = {}
	for _, desc in ipairs(rigModel:GetDescendants()) do
		if desc:IsA("Motor6D") and desc.Part1 then
			motorByPart1[desc.Part1.Name] = desc
		end
	end

	-- Parse KeyframeSequence poses & markers
	local kfsList = bodyKfs:GetKeyframes()
	table.sort(kfsList, function(a, b) return a.Time < b.Time end)

	local poseTracks = {} -- [part1Name] = { {t=..., cf=...}, ... }
	local markerTracks = { FaceFull = {}, FaceEye = {}, FaceMouth = {} }
	local kfsDuration = 0

	for _, kf in ipairs(kfsList) do
		if kf.Time > kfsDuration then kfsDuration = kf.Time end
		for _, desc in ipairs(kf:GetDescendants()) do
			if desc:IsA("Pose") and desc.Weight > 0 then
				if not poseTracks[desc.Name] then poseTracks[desc.Name] = {} end
				table.insert(poseTracks[desc.Name], { t = kf.Time, cf = desc.CFrame })
			end
		end
		for _, mk in ipairs(kf:GetMarkers()) do
			if markerTracks[mk.Name] then
				table.insert(markerTracks[mk.Name], { t = kf.Time, val = mk.Value })
			end
		end
	end

	local facePartNames = { RBXFullFacePart = true, RBXEyePart = true, RBXMouthPart = true }
	local kfsHasFaceMotion = (poseTracks.RBXEyePart ~= nil) or (poseTracks.RBXMouthPart ~= nil) or (poseTracks.RBXFullFacePart ~= nil)
	local kfsHasFaceMarkers = (#markerTracks.FaceEye > 0) or (#markerTracks.FaceMouth > 0) or (#markerTracks.FaceFull > 0)

	-- Backup original C0 of every motor we will animate, and clear any leftover Transform from Eclipse/Animation Editor!
	table.clear(savedBodyMotors)
	for partName, motor in pairs(motorByPart1) do
		if poseTracks[partName] then
			local baseC0 = motor:GetAttribute("FaceAnim_BaseC0")
			if typeof(baseC0) ~= "CFrame" then
				baseC0 = motor.C0
				motor:SetAttribute("FaceAnim_BaseC0", baseC0)
			end
			savedBodyMotors[motor] = baseC0
			motor.Transform = CFrame.new()
		end
	end

	local duration = math.max(kfsDuration, (faceData and faceData.duration_sec) or 0, 0.1)
	local origDecal = head:FindFirstChild("face") or head:FindFirstChildOfClass("Decal")
	local origTex = head:GetAttribute("FaceAnim_OrigTexture") or ""
	if not (failedIds and #failedIds > 0) and not wasSkipped then
		setStatus(string.format(L("playing_both"), bodyKfs.Name, duration), C.green)
	end

	startPreviewHeartbeat({
		mode = "both",
		head = head,
		rigModel = rigModel,
		faceData = faceData,
		poseTracks = poseTracks,
		motorByPart1 = motorByPart1,
		markerTracks = markerTracks,
		kfsHasFaceMarkers = kfsHasFaceMarkers,
		origDecal = origDecal,
		origTex = origTex,
		duration = duration,
		fps = (faceData and tonumber(faceData.fps)) or 30,
		frameStart = (faceData and tonumber(faceData.frame_start)) or 1,
		curTime = 0,
		paused = false,
	})
	end

	if faceData then
		preloadFaceDataAsync(faceData, launchCombined)
	else
		launchCombined({}, false)
	end
end
playBothBtn.MouseButton1Click:Connect(function() C.triggerCombinedPreview() end)

-- ============================================================================
-- SAVED CUTSCENE PACKS BROWSER (CLICK ANY PACK TO PREVIEW)
-- ============================================================================
local function previewSavedCutscenePack(pack)
	if not pack or not pack.Parent then return end
	stopPreview()
	local head, rigModel = findHeadFromSelection()
	if not head then
		setStatus(L("err_no_head"), C.red)
		return
	end

	-- Read FaceData from pack
	local faceData = nil
	local faceMod = pack:FindFirstChild("FaceData")
	if faceMod and faceMod:IsA("ModuleScript") then
		local okReq, res = pcall(require, faceMod)
		if okReq and type(res) == "table" then
			faceData = res
		elseif okReq and type(res) == "string" then
			local okDec, dec = pcall(function() return HttpService:JSONDecode(res) end)
			if okDec and type(dec) == "table" then faceData = dec end
		end
	end

	if faceData then
		local okRig, rigErr = validateRigForFaceData(head, faceData)
		if not okRig then
			setStatus(rigErr, C.red)
			return
		end
		-- Populate JSON panel with Saved Pack's FaceData (backup original JSON to restore on Stop!)
		local okEnc, packJsonStr = pcall(function() return HttpService:JSONEncode(faceData) end)
		if okEnc and type(packJsonStr) == "string" then
			C.savedPackJsonBackup = jsonInput.Text or ""
			C.activeSavedPackName = pack.Name
			jsonInput.Text = packJsonStr
			updateLiveJsonFeedback()
		end
	end

	local function launchSavedPackNow()
		if not head or not head.Parent then return end
		local bodyKfs = pack:FindFirstChild("BodyAnim")
		if bodyKfs and bodyKfs:IsA("KeyframeSequence") and rigModel then
			local motorByPart1 = {}
			for _, desc in ipairs(rigModel:GetDescendants()) do
				if desc:IsA("Motor6D") and desc.Part1 then
					motorByPart1[desc.Part1.Name] = desc
				end
			end
			local kfsList = bodyKfs:GetKeyframes()
			table.sort(kfsList, function(a, b) return a.Time < b.Time end)
			local poseTracks = {}
			local kfsDuration = 0
			for _, kf in ipairs(kfsList) do
				if kf.Time > kfsDuration then kfsDuration = kf.Time end
				for _, desc in ipairs(kf:GetDescendants()) do
					if desc:IsA("Pose") and desc.Weight > 0 then
						if not poseTracks[desc.Name] then poseTracks[desc.Name] = {} end
						table.insert(poseTracks[desc.Name], { t = kf.Time, cf = desc.CFrame })
					end
				end
			end
			table.clear(savedBodyMotors)
			for _, m in pairs(motorByPart1) do
				local baseC0 = m:GetAttribute("FaceAnim_BaseC0")
				if typeof(baseC0) ~= "CFrame" then
					baseC0 = m.C0
					m:SetAttribute("FaceAnim_BaseC0", baseC0)
				end
				savedBodyMotors[m] = baseC0
				m.Transform = CFrame.new()
			end
			local faceDur = faceData and (tonumber(faceData.duration_sec) or 0) or 0
			local duration = math.max(kfsDuration, faceDur, 0.1)
			setStatus(string.format(L("playing_pack"), pack.Name), C.green)
			startPreviewHeartbeat({
				mode = "both",
				head = head,
				rigModel = rigModel,
				faceData = faceData,
				poseTracks = poseTracks,
				motorByPart1 = motorByPart1,
				duration = duration,
				fps = (faceData and tonumber(faceData.fps)) or 30,
				frameStart = (faceData and tonumber(faceData.frame_start)) or 1,
				curTime = 0,
				paused = false,
			})
		elseif faceData then
			local duration = math.max(tonumber(faceData.duration_sec) or 3.0, 0.1)
			setStatus(string.format(L("playing_pack"), pack.Name), C.green)
			startPreviewHeartbeat({
				mode = "face",
				head = head,
				faceData = faceData,
				duration = duration,
				fps = tonumber(faceData.fps) or 30,
				frameStart = tonumber(faceData.frame_start) or 1,
				curTime = 0,
				paused = false,
			})
		else
			setStatus(L("err_json"), C.red)
		end
	end

	if faceData then
		preloadFaceDataAsync(faceData, launchSavedPackNow)
	else
		launchSavedPackNow()
	end
end

local savedPacksConns = {}
local function refreshSavedPacksList()
	for _, ch in ipairs(savedPacksList:GetChildren()) do
		if ch:IsA("GuiObject") then ch:Destroy() end
	end
	local rootFolder = ReplicatedStorage:FindFirstChild("RBXCutscenes")
	if not rootFolder then
		savedPacksWrap.Visible = false
		return
	end
	local packs = {}
	for _, ch in ipairs(rootFolder:GetChildren()) do
		if ch:IsA("Folder") and (ch:FindFirstChild("FaceData") or ch:FindFirstChild("BodyAnim")) then
			table.insert(packs, ch)
		end
	end
	table.sort(packs, function(a, b) return a.Name < b.Name end)
	if #packs == 0 then
		savedPacksWrap.Visible = false
		return
	end
	savedPacksWrap.Visible = true
	for idx, pack in ipairs(packs) do
		local hasBody = pack:FindFirstChild("BodyAnim") ~= nil
		local rowBtn = Instance.new("TextButton")
		rowBtn.Size = UDim2.new(1, 0, 0, 26)
		rowBtn.BackgroundColor3 = C.tabIdle
		rowBtn.TextColor3 = C.text
		rowBtn.Text = "  ▶  " .. pack.Name .. (hasBody and "  [Body+Face]" or "  [Face]")
		rowBtn.TextXAlignment = Enum.TextXAlignment.Left
		rowBtn.TextTruncate = Enum.TextTruncate.AtEnd
		rowBtn.Font = Enum.Font.GothamBold
		rowBtn.TextSize = 11
		rowBtn.AutoButtonColor = false
		rowBtn.LayoutOrder = idx
		rowBtn.Parent = savedPacksList
		addCorner(rowBtn, 5)
		addStroke(rowBtn, C.stroke, 1)
		rowBtn.MouseEnter:Connect(function() rowBtn.BackgroundColor3 = brighten(C.tabIdle, 0.08) end)
		rowBtn.MouseLeave:Connect(function() rowBtn.BackgroundColor3 = C.tabIdle end)
		rowBtn.MouseButton1Click:Connect(function()
			previewSavedCutscenePack(pack)
		end)
	end
end

local function attachSavedPacksWatchers()
	for _, c in ipairs(savedPacksConns) do c:Disconnect() end
	table.clear(savedPacksConns)
	local rootFolder = ReplicatedStorage:FindFirstChild("RBXCutscenes")
	if rootFolder then
		table.insert(savedPacksConns, rootFolder.ChildAdded:Connect(function() task.defer(refreshSavedPacksList) end))
		table.insert(savedPacksConns, rootFolder.ChildRemoved:Connect(function() task.defer(refreshSavedPacksList) end))
	end
end

ReplicatedStorage.ChildAdded:Connect(function(ch)
	if ch.Name == "RBXCutscenes" then
		task.defer(function()
			attachSavedPacksWatchers()
			refreshSavedPacksList()
		end)
	end
end)
ReplicatedStorage.ChildRemoved:Connect(function(ch)
	if ch.Name == "RBXCutscenes" then
		task.defer(refreshSavedPacksList)
	end
end)
attachSavedPacksWatchers()
refreshSavedPacksList()

saveModBtn.MouseButton1Click:Connect(function()
	local data = loadFaceData()
	if not data then
		setStatus(L("err_json"), C.red)
		return
	end
	ensurePlayerModule()
	local folder = ReplicatedStorage:FindFirstChild("RBXFaceAnims")
	if not folder then
		folder = Instance.new("Folder")
		folder.Name = "RBXFaceAnims"
		folder.Parent = ReplicatedStorage
	end
	local rawJson = loadedFileRaw or ((jsonInput.Text and jsonInput.Text:match("%S") and jsonInput.Text ~= loadedFileTag) and jsonInput.Text) or HttpService:JSONEncode(data)
	local mod = writeFaceDataModule(
		folder,
		"FaceAnim_" .. tostring(os.time()),
		rawJson,
		"-- RBX Face Studio v5.50 Data Module\n--   local RBXFacePlayer = require(game.ReplicatedStorage.RBXFacePlayer)\n--   local faceData = require(script)\n--   local cs = RBXFacePlayer.PlayCutscene(character, \"rbxassetid://YOUR_BODY_ANIM_ID\", faceData, false)"
	)
	Selection:Set({mod})
	setStatus(string.format(L("saved_mod"), mod.Name), C.purple)
end)

-- ============================================================================
-- SHARED BUILDER: CREATE NEW FACE KFS OR MERGE INTO RBXMONKEY BODY KFS
-- ============================================================================
local function buildOrMergeKeyframeSequence(mergeMode)
	stopPreview()
	local head, model = findHeadFromSelection()
	local sourceBodyKfs = nil

	if mergeMode then
		sourceBodyKfs = resolveTargetBodyKfs(model)
		if not sourceBodyKfs then
			setStatus(L("err_no_kfs"), C.red)
			return
		end
		if not head then
			local cur = sourceBodyKfs.Parent
			while cur and cur ~= game do
				if cur:IsA("Model") and cur:FindFirstChild("Head") then
					model = cur
					head = cur:FindFirstChild("Head")
					break
				end
				cur = cur.Parent
			end
		end
	end

	if not head then
		setStatus(L("err_no_head"), C.red)
		return
	end

	local data = loadFaceData()
	if not data then
		setStatus(L("err_json"), C.red)
		return
	end
	if ensurePluginExtraLayersFromData then
		ensurePluginExtraLayersFromData(head, data)
	end

	local origDecal = head:FindFirstChild("face") or head:FindFirstChildOfClass("Decal")
	if origDecal and not head:GetAttribute("FaceAnim_OrigTexture") then
		head:SetAttribute("FaceAnim_OrigTexture", origDecal.Texture)
	end
	ensurePluginMotorDecalLayer(head, "RBXFullFacePart", "FullFaceMotor", 0.004)
	ensurePluginMotorDecalLayer(head, "RBXEyePart", "EyeMotor", 0.006)
	ensurePluginMotorDecalLayer(head, "RBXMouthPart", "MouthMotor", 0.010)
	ensurePlayerModule()

	local rigModel = model or head.Parent
	local animSaves = rigModel:FindFirstChild("AnimSaves")
	if not animSaves then
		animSaves = Instance.new("Model")
		animSaves.Name = "AnimSaves"
		animSaves.Parent = rigModel
	end

	local kfs
	local isMerging = (mergeMode and sourceBodyKfs ~= nil)
	if isMerging then
		-- Clone original rbxmonkey KFS safely so user never loses their raw body animation
		kfs = sourceBodyKfs:Clone()
		local baseName = sourceBodyKfs.Name:gsub("_WithFace$", "")
		kfs.Name = baseName .. "_WithFace"
	else
		kfs = Instance.new("KeyframeSequence")
		kfs.Name = "RBXFaceAnim_" .. tostring(os.time())
		kfs.Loop = false
		kfs.Priority = Enum.AnimationPriority.Action
	end

	local lim = (data.limit_enabled == true)
	local isR15 = (rigModel:FindFirstChild("UpperTorso") ~= nil)
	local fps = math.max(1, tonumber(data.fps) or 24)

	local timeMap = {}
	local function addTime(tv)
		if tv ~= nil and tv >= 0 then
			timeMap[string.format("%.4f", tv)] = tv
		end
	end
	local function addListTimes(list)
		if not list then return end
		for _, item in ipairs(list) do addTime(item.time_sec) end
	end
	local function bakeSpan(list)
		if not list or #list < 2 then return end
		local step = 1 / fps
		for i = 1, #list - 1 do
			local a, b = list[i], list[i + 1]
			local changed = (math.abs((a.x or 0) - (b.x or 0)) > 1e-4) or (math.abs((a.y or 0) - (b.y or 0)) > 1e-4)
			if changed and a.time_sec and b.time_sec then
				local t = a.time_sec
				while t < b.time_sec - 1e-4 do
					addTime(t)
					t = t + step
				end
			end
		end
	end

	addListTimes(data.face_keyframes)
	addListTimes(data.face_transforms)
	addListTimes(data.eye_keyframes)
	addListTimes(data.eye_transforms)
	addListTimes(data.mouth_keyframes)
	addListTimes(data.mouth_transforms)
	bakeSpan(data.face_transforms)
	bakeSpan(data.eye_transforms)
	bakeSpan(data.mouth_transforms)

	local existingByKey = {}
	-- Extract body pose tracks + parent hierarchy from sourceBodyKfs so newly inserted face frames also carry smooth interpolated body poses!
	local bodyPoseTracks = {} -- [poseName] = { {t=..., cf=...}, ... }
	local bodyParentMap = {}  -- [poseName] = parentPoseName (nil if direct child of Keyframe)
	local bodyPoseOrder = {}  -- topological order of pose names

	if isMerging then
		local srcFrames = kfs:GetKeyframes()
		table.sort(srcFrames, function(a, b) return a.Time < b.Time end)
		local seenOrder = {}
		local function walkPoses(inst, parentName, t)
			for _, ch in ipairs(inst:GetChildren()) do
				if ch:IsA("Pose") then
					if not FACE_ONLY_PARTS[ch.Name] then
						if not seenOrder[ch.Name] then
							seenOrder[ch.Name] = true
							bodyParentMap[ch.Name] = parentName
							table.insert(bodyPoseOrder, ch.Name)
						end
						if ch.Weight > 0 then
							if not bodyPoseTracks[ch.Name] then bodyPoseTracks[ch.Name] = {} end
							table.insert(bodyPoseTracks[ch.Name], { t = t, cf = ch.CFrame })
						end
					end
					walkPoses(ch, ch.Name, t)
				end
			end
		end

		for _, kf in ipairs(srcFrames) do
			local tk = string.format("%.4f", kf.Time)
			existingByKey[tk] = kf
			timeMap[tk] = kf.Time
			walkPoses(kf, nil, kf.Time)
			-- Remove any stale Face* markers before re-writing
			for _, mk in ipairs(kf:GetMarkers()) do
				if mk.Name == "FaceEye" or mk.Name == "FaceMouth" or mk.Name == "FaceFull" then
					kf:RemoveMarker(mk)
				end
			end
		end
	end

	local times = {}
	for _, tv in pairs(timeMap) do table.insert(times, tv) end
	table.sort(times)
	if #times == 0 then times = {0} end

	local function indexByTime(list)
		local m = {}
		if not list then return m end
		for _, item in ipairs(list) do
			if item.time_sec ~= nil then
				m[string.format("%.4f", item.time_sec)] = item
			end
		end
		return m
	end
	local faceAt = indexByTime(data.face_keyframes)
	local eyeAt = indexByTime(data.eye_keyframes)
	local mouthAt = indexByTime(data.mouth_keyframes)

	local function ensurePose(parentInst, name, defaultWeight)
		local p = parentInst:FindFirstChild(name)
		if not p or not p:IsA("Pose") then
			p = Instance.new("Pose")
			p.Name = name
			p.Weight = defaultWeight or 1
			p.Parent = parentInst
		end
		return p
	end

	for _, t in ipairs(times) do
		local tKey = string.format("%.4f", t)
		local kf = existingByKey[tKey]
		local isNewKf = (kf == nil)
		if isNewKf then
			kf = Instance.new("Keyframe")
			kf.Time = t
			-- Populate interpolated body poses on newly inserted face keyframes so Eclipse/Moon/Animator never drop body motion!
			if isMerging then
				local created = {}
				for _, pName in ipairs(bodyPoseOrder) do
					local parentName = bodyParentMap[pName]
					local parentInst = (parentName and created[parentName]) or kf
					local track = bodyPoseTracks[pName]
					local p = ensurePose(parentInst, pName, track and 1 or 0)
					if track then
						local cf = samplePoseTrack(track, t)
						if cf then
							p.CFrame = cf
							p.Weight = 1
						end
					end
					created[pName] = p
				end
			end
		end

		local hrpPose = ensurePose(kf, "HumanoidRootPart", 0)
		local headParentPose
		if isR15 then
			local lt = ensurePose(hrpPose, "LowerTorso", 0)
			headParentPose = ensurePose(lt, "UpperTorso", 0)
		else
			headParentPose = ensurePose(hrpPose, "Torso", 0)
		end
		local headPose = ensurePose(headParentPose, "Head", 0)

		if data.mode == "FULL" then
			local fx, fy, _, _, frot = sampleTransform(data.face_transforms, t)
			local fpPose = ensurePose(headPose, "RBXFullFacePart", 1)
			fpPose.Weight = 1
			fpPose.CFrame = computeOrbitCFrame(head, fx, fy, lim, frot)
			-- Clear any stale SPLIT poses left over from rbxmonkey
			for _, unusedName in ipairs({"RBXEyePart", "RBXMouthPart"}) do
				local oldP = headPose:FindFirstChild(unusedName)
				if oldP and oldP:IsA("Pose") then
					oldP.CFrame = CFrame.new()
					oldP.Weight = 0
				end
			end

			if faceAt[tKey] then
				local mk = Instance.new("KeyframeMarker")
				mk.Name = "FaceFull"
				mk.Value = faceAt[tKey].roblox_texture_url or ""
				kf:AddMarker(mk)
			end
		else
			local ex, ey, _, _, erot = sampleTransform(data.eye_transforms, t)
			local ePose = ensurePose(headPose, "RBXEyePart", 1)
			ePose.Weight = 1
			ePose.CFrame = computeOrbitCFrame(head, ex, ey, lim, erot)

			local mx, my, _, _, mrot = sampleTransform(data.mouth_transforms, t)
			local mPose = ensurePose(headPose, "RBXMouthPart", 1)
			mPose.Weight = 1
			mPose.CFrame = computeOrbitCFrame(head, mx, my, lim, mrot)

			-- Clear any stale FULL pose left over from rbxmonkey
			local oldFull = headPose:FindFirstChild("RBXFullFacePart")
			if oldFull and oldFull:IsA("Pose") then
				oldFull.CFrame = CFrame.new()
				oldFull.Weight = 0
			end

			if eyeAt[tKey] then
				local mk = Instance.new("KeyframeMarker")
				mk.Name = "FaceEye"
				mk.Value = eyeAt[tKey].roblox_texture_url or ""
				kf:AddMarker(mk)
			end
			if mouthAt[tKey] then
				local mk = Instance.new("KeyframeMarker")
				mk.Name = "FaceMouth"
				mk.Value = mouthAt[tKey].roblox_texture_url or ""
				kf:AddMarker(mk)
			end
		end

		if isNewKf then
			kfs:AddKeyframe(kf)
		end
	end

	kfs.Parent = animSaves
	-- Apply frame 0 face decals with Transparency = 0 so Eclipse / Moon / Animation Editor immediately show the face!
	applyFaceDataAtTime(head, data, 0, false)

	if isMerging then
		boundBodyKfs = kfs
		updateBoundKfsLabel()
		setStatus(string.format(L("merged_kfs"), #times, kfs.Name), C.green)
	else
		setStatus(string.format(L("saved_kfs"), #times, kfs.Name), C.amber)
	end
	Selection:Set({kfs})
end

mergeKfsBtn.MouseButton1Click:Connect(function()
	buildOrMergeKeyframeSequence(true)
end)

makeScriptBtn.MouseButton1Click:Connect(function()
	ensurePlayerModule()
	local _, rigModel = findHeadFromSelection()
	local folder = ReplicatedStorage:FindFirstChild("RBXFaceAnims")
	local latestModName = "FaceAnim_XXXX"
	if folder then
		local ch = folder:GetChildren()
		for i = #ch, 1, -1 do
			if ch[i]:IsA("ModuleScript") then
				latestModName = ch[i].Name
				break
			end
		end
	end

	local sc = Instance.new("Script")
	sc.Name = "RBXFaceCutsceneExample"
	sc.Disabled = true
	sc.Source = [[-- RBX Face Studio v5.50 — Cutscene / Synchronized Playback Example
-- 1) Publish your merged KeyframeSequence (AnimSaves/<Name>_WithFace) to Roblox and copy its Animation ID.
-- 2) Paste the Animation ID below and set Enabled = true (or call PlayCutscene from your own LocalScript/Script).

local ReplicatedStorage = game:GetService("ReplicatedStorage")
local RBXFacePlayer = require(ReplicatedStorage:WaitForChild("RBXFacePlayer"))

local CHARACTER = script.Parent -- Put this script inside your Rig, or reference your character model
local ANIMATION_ID = "rbxassetid://YOUR_PUBLISHED_ANIM_ID"
local LOOPED = true

-- METHOD A (Recommended — uses saved ModuleScript for 100% smooth face motion + decals synced to body AnimationTrack):
local faceAnims = ReplicatedStorage:FindFirstChild("RBXFaceAnims")
local faceMod = faceAnims and faceAnims:FindFirstChild("]] .. latestModName .. [[")
local faceData = faceMod and require(faceMod) or nil

-- METHOD B (If you published the merged _WithFace KeyframeSequence with KeyframeMarkers, faceData can be nil!):
local cutscene = RBXFacePlayer.PlayCutscene(CHARACTER, ANIMATION_ID, faceData, LOOPED)

-- To stop later:
-- cutscene:Stop()
]]
	sc.Parent = rigModel or ReplicatedStorage
	Selection:Set({sc})
	setStatus(string.format(L("made_script"), sc:GetFullName()), C.blue)
end)

-- ============================================================================
-- TAB 2: FACEPACK PNG EXPORTER
-- ============================================================================
;(function()
	local GENERIC = { decal = true, decals = true, face = true, texture = true, textures = true, image = true, images = true, part = true, parts = true, meshpart = true, meshparts = true, model = true }

	local function sanitize(raw)
		local s = tostring(raw or "face"):gsub("[\\/:*?\"<>|%c]", "_"):gsub("%s+", "_"):gsub("_+", "_")
		s = s:gsub("^_+", ""):gsub("_+$", "")
		return s ~= "" and s or "face"
	end

	local function extractId(tex)
		if not tex or tex == "" then return nil end
		return string.match(tex, "rbxassetid://(%d+)") or string.match(tex, "[?&]id=(%d+)") or string.match(tex, "(%d%d%d%d+)")
	end

	local function scanDecals()
		local sel = Selection:Get()
		if #sel == 0 then
			setStatus(L("exp_none"), C.amber)
			return nil
		end
		local items, seen = {}, {}
		local function addDecal(d, rootInst)
			local id = extractId(d.Texture)
			if not id then return end
			local dn, pn = d.Name or "", (d.Parent and d.Parent.Name) or ""
			local name = (dn ~= "" and not GENERIC[string.lower(dn)]) and sanitize(dn)
				or ((pn ~= "" and not GENERIC[string.lower(pn)]) and sanitize(pn) or sanitize(dn))
			local cat = ""
			if pngUI.keepSubfolders then
				local cur = d.Parent
				while cur and cur ~= rootInst and cur ~= game do
					if cur:IsA("Folder") or cur:IsA("Model") then
						local lowName = string.lower(string.gsub(cur.Name or "", "^%s*(.-)%s*$", "%1"))
						if not GENERIC[lowName] then
							cat = sanitize(cur.Name)
							break
						end
					end
					cur = cur.Parent
				end
			end
			local key = cat .. "::" .. name .. "::" .. id
			if seen[key] then return end
			seen[key] = true
			local fname = (string.sub(name, -(#id + 1)) == ("_" .. id) or name == id) and (name .. ".png") or (name .. "_" .. id .. ".png")
			table.insert(items, { name = name, asset_id = id, catalog = cat, filename = fname, texture = d.Texture })
		end
		for _, r in ipairs(sel) do
			if r:IsA("Decal") then addDecal(r, r)
			else
				for _, desc in ipairs(r:GetDescendants()) do
					if desc:IsA("Decal") then addDecal(desc, r) end
				end
			end
		end
		local payload = { schema = "rbx_facepack_export.v1", count = #items, items = items }
		setStatus(string.format(L("exp_found"), #items), C.green)
		pngUI.expPreview.Text = HttpService:JSONEncode(payload)
		return payload
	end

	pngUI.scanBtn.MouseButton1Click:Connect(scanDecals)
	local isExportingPngs = false
	pngUI.exportBtn.MouseButton1Click:Connect(function()
		if isExportingPngs then return end
		local p = scanDecals()
		if not p or p.count == 0 then return end
		isExportingPngs = true
		local ok, resp = pcall(function()
			return HttpService:PostAsync(BRIDGE_URL, HttpService:JSONEncode(p), Enum.HttpContentType.ApplicationJson, false)
		end)
		isExportingPngs = false
		if ok then
			setStatus(string.format(L("exp_ok"), tostring(resp)), C.green)
		else
			setStatus(L("exp_nobridge"), C.red)
		end
	end)
end)()

toggleBtn.Click:Connect(function()
	widget.Enabled = not widget.Enabled
end)
