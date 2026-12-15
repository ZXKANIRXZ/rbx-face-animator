-- RBX Facepack Exporter Plugin for Roblox Studio
-- Scans selected Models/Folders/Parts for Decals and exports name_id.png metadata
-- to the companion Windows PNG downloader (http://127.0.0.1:28765/export)

local Selection = game:GetService("Selection")
local HttpService = game:GetService("HttpService")

local BRIDGE_URL = "http://127.0.0.1:28765/export"

local toolbar = plugin:CreateToolbar("RBX Face Exporter")
local toggleBtn = toolbar:CreateButton(
	"FacePackExporter",
	"Seçili Part/Model/Folder içindeki Decal yüzleri şeffaf PNG (name_id.png) olarak dışa aktar",
	"rbxassetid://4458901886"
)
toggleBtn.ClickableWhenViewportHidden = true

local widgetInfo = DockWidgetPluginGuiInfo.new(
	Enum.InitialDockState.Float,
	false,
	false,
	360,
	420,
	280,
	300
)
local widget = plugin:CreateDockWidgetPluginGui("RBXFaceExporterWidget", widgetInfo)
widget.Title = "RBX Facepack Exporter"

-- === UI ===
local root = Instance.new("Frame")
root.Size = UDim2.fromScale(1, 1)
root.BackgroundColor3 = Color3.fromRGB(36, 36, 40)
root.BorderSizePixel = 0
root.Parent = widget

local pad = Instance.new("UIPadding")
pad.PaddingTop = UDim.new(0, 10)
pad.PaddingBottom = UDim.new(0, 10)
pad.PaddingLeft = UDim.new(0, 10)
pad.PaddingRight = UDim.new(0, 10)
pad.Parent = root

local listLayout = Instance.new("UIListLayout")
listLayout.Padding = UDim.new(0, 8)
listLayout.SortOrder = Enum.SortOrder.LayoutOrder
listLayout.Parent = root

local function makeLabel(text, sizeY, order, color)
	local lbl = Instance.new("TextLabel")
	lbl.Size = UDim2.new(1, 0, 0, sizeY)
	lbl.BackgroundTransparency = 1
	lbl.Text = text
	lbl.TextColor3 = color or Color3.fromRGB(235, 235, 240)
	lbl.TextXAlignment = Enum.TextXAlignment.Left
	lbl.TextWrapped = true
	lbl.Font = Enum.Font.GothamMedium
	lbl.TextSize = 13
	lbl.LayoutOrder = order
	lbl.Parent = root
	return lbl
end

local function makeButton(text, bgColor, order)
	local btn = Instance.new("TextButton")
	btn.Size = UDim2.new(1, 0, 0, 34)
	btn.BackgroundColor3 = bgColor
	btn.TextColor3 = Color3.fromRGB(255, 255, 255)
	btn.Text = text
	btn.Font = Enum.Font.GothamBold
	btn.TextSize = 13
	btn.AutoButtonColor = true
	btn.LayoutOrder = order
	local corner = Instance.new("UICorner")
	corner.CornerRadius = UDim.new(0, 6)
	corner.Parent = btn
	btn.Parent = root
	return btn
end

makeLabel("1) Explorer'da Facepack Folder/Model/Part seç.\n2) 'Tara' veya direkt 'PC'ye PNG İndir' butonuna bas.", 36, 1)

local scanBtn = makeButton("Seçili Decalleri Tara (Scan)", Color3.fromRGB(58, 118, 210), 2)
local exportBtn = makeButton("PC'ye Şeffaf PNG İndir (Bridge)", Color3.fromRGB(46, 158, 86), 3)

local statusLbl = makeLabel("Hazır. Henüz tarama yapılmadı.", 32, 4, Color3.fromRGB(185, 215, 255))

local previewBox = Instance.new("TextBox")
previewBox.Size = UDim2.new(1, 0, 1, -180)
previewBox.BackgroundColor3 = Color3.fromRGB(24, 24, 28)
previewBox.TextColor3 = Color3.fromRGB(210, 220, 230)
previewBox.TextXAlignment = Enum.TextXAlignment.Left
previewBox.TextYAlignment = Enum.TextYAlignment.Top
previewBox.MultiLine = true
previewBox.ClearTextOnFocus = false
previewBox.TextEditable = false
previewBox.TextWrapped = true
previewBox.Font = Enum.Font.Code
previewBox.TextSize = 11
previewBox.Text = "-- Taranan yüzler ve JSON çıktısı burada görünür --"
previewBox.LayoutOrder = 5
previewBox.Parent = root

-- === SCANNER LOGIC ===
local GENERIC_DECAL_NAMES = {
	decal = true,
	face = true,
	texture = true,
	image = true,
	part = true,
	meshpart = true,
}

local function sanitizeName(raw)
	local s = tostring(raw or "face"):gsub("[\\/:*?\"<>|%c]", "_")
	s = s:gsub("%s+", "_")
	s = s:gsub("_+", "_")
	s = s:gsub("^_+", ""):gsub("_+$", "")
	if s == "" then
		s = "face"
	end
	return s
end

local function extractAssetId(textureStr)
	if not textureStr or textureStr == "" then
		return nil
	end
	-- Matches rbxassetid://12345, ?id=12345, or standalone digits
	local id = string.match(textureStr, "rbxassetid://(%d+)")
		or string.match(textureStr, "[?&]id=(%d+)")
		or string.match(textureStr, "(%d%d%d%d+)")
	return id
end

local function findCatalogName(decal, rootInstance)
	-- Walk up from decal.Parent to rootInstance; first Folder/Model below root is the catalog!
	local cur = decal.Parent
	if cur and cur:IsA("BasePart") then
		cur = cur.Parent
	end
	while cur and cur ~= rootInstance and cur ~= game do
		if cur:IsA("Folder") or cur:IsA("Model") then
			return sanitizeName(cur.Name)
		end
		cur = cur.Parent
	end
	return ""
end

local function chooseBestName(decal)
	local dName = decal.Name or ""
	local pName = (decal.Parent and decal.Parent.Name) or ""
	if dName ~= "" and not GENERIC_DECAL_NAMES[string.lower(dName)] then
		return sanitizeName(dName)
	end
	if pName ~= "" and not GENERIC_DECAL_NAMES[string.lower(pName)] then
		return sanitizeName(pName)
	end
	return sanitizeName(dName ~= "" and dName or "face")
end

local lastPayload = nil

local function scanSelection()
	local sel = Selection:Get()
	if #sel == 0 then
		statusLbl.Text = "Uyarı: Explorer'da hiçbir şey seçili değil!"
		statusLbl.TextColor3 = Color3.fromRGB(255, 190, 90)
		return nil
	end

	local items = {}
	local seen = {}

	local function processDecal(decal, rootInst)
		local assetId = extractAssetId(decal.Texture)
		if not assetId then
			return
		end
		local name = chooseBestName(decal)
		local catalog = findCatalogName(decal, rootInst)
		local dedupeKey = catalog .. "::" .. name .. "::" .. assetId
		if seen[dedupeKey] then
			return
		end
		seen[dedupeKey] = true

		-- Avoid duplicating ID if name already ends with _<id>
		local filename
		if string.sub(name, -(#assetId + 1)) == ("_" .. assetId) or name == assetId then
			filename = name .. ".png"
		else
			filename = name .. "_" .. assetId .. ".png"
		end

		table.insert(items, {
			name = name,
			asset_id = assetId,
			catalog = catalog,
			filename = filename,
			texture = decal.Texture,
			part_name = decal.Parent and decal.Parent.Name or "",
		})
	end

	for _, rootInst in ipairs(sel) do
		if rootInst:IsA("Decal") then
			processDecal(rootInst, rootInst)
		else
			for _, desc in ipairs(rootInst:GetDescendants()) do
				if desc:IsA("Decal") then
					processDecal(desc, rootInst)
				end
			end
		end
	end

	local payload = {
		schema = "rbx_facepack_export.v1",
		count = #items,
		items = items,
	}
	lastPayload = payload

	local ok, encoded = pcall(function()
		return HttpService:JSONEncode(payload)
	end)

	if #items == 0 then
		statusLbl.Text = "Seçimde geçerli Texture ID içeren Decal bulunamadı."
		statusLbl.TextColor3 = Color3.fromRGB(255, 160, 120)
		previewBox.Text = "[]"
	else
		statusLbl.Text = string.format("Bulundu: %d adet Decal! (name_id.png hazır)", #items)
		statusLbl.TextColor3 = Color3.fromRGB(130, 240, 160)
		previewBox.Text = ok and encoded or "JSON encode error"
	end
	return payload
end

scanBtn.MouseButton1Click:Connect(function()
	scanSelection()
end)

exportBtn.MouseButton1Click:Connect(function()
	local payload = scanSelection()
	if not payload or payload.count == 0 then
		return
	end

	statusLbl.Text = "PC Bridge'e gönderiliyor (Windows klasör penceresini kontrol et)..."
	statusLbl.TextColor3 = Color3.fromRGB(255, 225, 120)

	local body = HttpService:JSONEncode(payload)
	local ok, resp = pcall(function()
		return HttpService:PostAsync(BRIDGE_URL, body, Enum.HttpContentType.ApplicationJson, false)
	end)

	if ok then
		statusLbl.Text = "Başarılı! " .. tostring(resp)
		statusLbl.TextColor3 = Color3.fromRGB(120, 245, 150)
	else
		statusLbl.Text = "Bridge bağlantısı yok! Önce PC'de START_EXPORTER.bat çalıştır (veya alttaki JSON'u kopyala)."
		statusLbl.TextColor3 = Color3.fromRGB(255, 130, 130)
		warn("[RBX Face Exporter] Bridge error:", resp)
	end
end)

toggleBtn.Click:Connect(function()
	widget.Enabled = not widget.Enabled
end)
