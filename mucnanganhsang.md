# 3D MODEL SPECIFICATION SHEET: STYLIZED CUTTLEFISH (MỰC NANG)
**Platform / Target:** Antigravity 3D Real-time Engine (WebGL / Three.js / Game Asset)
**Asset Type:** Stylized Marine Creature / Character (Rig-Ready)
**Shading Style:** Flat Unlit / Stylized Solid Color (Không tả thực, không bóng đổ, không gradient, không glossy highlight)
**File Encoding:** UTF-8 (`spec.md`)

---

## 1. MÔ TẢ TỔNG QUAN NHÂN VẬT (CHARACTER OVERVIEW)
* **Tên Asset:** `SK_Cuttlefish` (nếu có gắn xương bơi) hoặc `SM_Cuttlefish` (nếu dùng làm prop tĩnh).
* **Cấu trúc hình khối (5 cụm bộ phận chính):**
  1. **Đầu & Chùm xúc tu (Red Head & Tentacles):** Khối đầu đỏ bo tròn mũm mĩm ở phía trước, có 2 thùy nhỏ nhô nhẹ phía trên gáy (lộ nhẹ ở góc nhìn từ sau). Phần dưới đầu thuôn thành chùm xúc tu đỏ uốn cong nhẹ xuống dưới và hơi kéo ra sau rồi nhọn dần tại mũi (gồm 4–5 thùy/cánh tay chính chụm sát nhau, có rãnh phân tách rõ giữa từng xúc tu ở mặt trước và mặt dưới).
  2. **Mắt tròn (Eyes — x2):** Đặt đối xứng hai bên hông phần đầu đỏ. Dạng đĩa tròn hơi lồi nhẹ với 2 vòng đồng tâm sắc nét: **vòng ngoài đen than** và **tâm tròn trắng tinh** (không có đồng tử thứ ba hay vệt lóa sáng trắng giả).
  3. **Mai lưng / Thân trên (Dorsal Mantle Dome):** Dáng vòm bầu dục nhọn đuôi hình lá bích (spade-shaped khi nhìn từ trên/dưới), nối liền khớp trơn với phần sau của đầu đỏ. Bề mặt phủ các **đốm bầu dục vàng nhạt sắc cạnh (hard-edged oval spots)** kích thước xen kẽ to–nhỏ, rải đều trên sống lưng và hai bên sườn mai.
  4. **Vây hông liên tục (Lateral Fin Skirt / Flange):** Một dải vây phẳng bo tròn mép, chạy vòng liên tục từ hai bên sau đầu, xòe rộng nhất ở giữa thân rồi vuốt nhọn gặp nhau tại chóp đuôi. Tạo thành đường ranh giới ngang rõ rệt giữa mai vàng phía trên và bụng kem phía dưới.
  5. **Bụng dưới (Ventral Belly):** Khối bụng bo cong tròn đầy phía dưới vây hông, phẳng mịn màu kem vàng nhạt, không họa tiết, không đốm, không phản chiếu sáng.

---

## 2. BẢNG MÃ MÀU CHUẨN (EXACT COLOR PALETTE)
> Gán màu **Flat Solid / Unlit** trực tiếp theo đúng mã HEX dưới đây (nhập thủ công, không dùng Eyedropper hút từ ảnh PNG).

| STT | Bộ phận (Region) | Mã HEX | Mã RGB | Vị trí áp dụng trên Model 3D |
| :-- | :--- | :--- | :--- | :--- |
| 1 | **Red Head & Tentacles** | `#E52329` | `229, 35, 41` | Toàn bộ khối đầu, thùy sau gáy và chùm xúc tu uốn cong |
| 2 | **Eye White Center** | `#FFFFFF` | `255, 255, 255` | Vòng tròn trắng chính giữa của cả 2 mắt |
| 3 | **Eye Black Ring** | `#1A1A1A` | `26, 26, 26` | Vòng viền đen dày bao quanh tròng trắng của 2 mắt |
| 4 | **Yellow Mantle** | `#FBC31D` | `251, 195, 29` | Toàn bộ bề mặt vòm mai lưng phía trên vây |
| 5 | **Pale Mantle Spots** | `#FCE676` | `252, 230, 118` | Các đốm bầu dục sắc cạnh phân bố trên mai lưng |
| 6 | **Lateral Fin Edge** | `#F5B612` | `245, 182, 18` | Toàn bộ dải vây hông bẹt xòe ngang quanh thân & chóp đuôi |
| 7 | **Ventral Belly** | `#FFF09D` | `255, 240, 157` | Toàn bộ bề mặt bụng cong phía dưới vây hông |

* **Màu tùy chọn (chỉ dùng nếu làm rãnh phân khối cho style Cel-Shaded nhẹ):** Đường rãnh hẹp giữa các xúc tu `#B3171D` | `RGB(179, 23, 29)`. Nếu làm Unlit thuần 100%, giữ nguyên `#E52329` cho toàn bộ đầu/xúc tu và để độ sâu hình học thật tự tách từng tay.

---

## 3. HỆ TỌA ĐỘ, PIVOT & KÍCH THƯỚC (COORDINATES, PIVOT & SCALE)
* **Đơn vị chuẩn:** Mét (`1.0 unit = 1.0 meter`). Bắt buộc **Apply All Transforms**:
  * `Location = (0, 0, 0)`
  * `Rotation = (0, 0, 0)`
  * `Scale = (1, 1, 1)`
* **Hệ trục tọa độ:**
  * **Môi trường dựng (Blender):** `Z-Up`, mặt trước (đầu & mắt) hướng về `-Y`.
  * **Xuất sang Antigravity (glTF / GLB / Three.js / WebGL):** Hệ tay phải **`Y-Up`**, **Front (đầu & mắt) hướng `+Z`**, **Back (chóp đuôi) hướng `-Z`**, **Up (mai lưng) hướng `+Y`**, **Right hướng `-X`**.
* **Điểm gốc (Pivot Point / Origin `[0, 0, 0]`) — chọn 1 trong 2 theo công dụng:**
  * **Mặc định — Sinh vật bơi lơ lửng (`Swimming Pivot`):** Đặt tại **trọng tâm hình học giữa thân** (ngay giao tuyến mặt phẳng vây hông ở trục giữa `X = 0.0`, vùng chuyển tiếp giữa bụng và mai) để xoay mũi/chúi đầu/uốn thân mượt tự nhiên dưới nước.
  * **Phương án phụ — Đặt trên mặt phẳng/bệ trưng bày (`Grounded Pivot`):** Đặt tại **`(X: 0.0, Y: 0.0, Z: 0.0)`** ngay điểm tiếp xúc thấp nhất dưới **chóp mũi xúc tu**.
* **Kích thước Bounding Box chuẩn (Y-Up, tư thế cân bằng nằm ngang):**
  * **Tổng chiều dài (Length - Z):** `0.90 m` (từ chóp mũi đầu/xúc tu phía trước `Z = +0.45 m` đến chóp nhọn vây đuôi `Z = -0.45 m`).
  * **Chiều rộng tối đa tính cả vây hông (Width - X):** `0.62 m` (`X = -0.31 m` đến `+0.31 m`, xòe rộng nhất ở đoạn giữa thân gần `Z = -0.05 m`).
  * **Tổng chiều cao (Height - Y):** `0.50 m` (từ chóp xúc tu cong xuống `Y = -0.26 m` đến đỉnh vòm mai lưng `Y = +0.24 m`).
* **Tỷ lệ & Tọa độ tương quan bộ phận (tham chiếu Local Space — Pivot trung tâm):**
  * **Phần mai lưng + bụng (Mantle Core):** Dài `~0.60 m` (`Z: +0.15 m` → `-0.45 m`), rộng lõi thân `~0.42 m`, cao vòm mai `~0.24 m` trên vây, bụng tròn sâu `~0.16 m` dưới vây.
  * **Dải vây hông (Lateral Fin):** Chìa ngang mỗi bên rộng `~0.10 m` tại chỗ rộng nhất, độ dày dải vây đều `~0.018–0.025 m`, bo tròn mép ngoài `R ≈ 0.01 m`.
  * **Khối đầu đỏ (Head):** Dài `~0.26 m` (`Z: +0.14 m` → `+0.40 m`), rộng `~0.34 m`, cắm chồng nhẹ `0.02 m` vào lõi thân vàng để kín khít không hở khe.
  * **Tâm mắt (x2):** `(X: ±0.155 m, Y: +0.065 m, Z: +0.28 m)`, bán kính vòng đen `R ≈ 0.058 m`, bán kính tròng trắng `R ≈ 0.027 m`.
  * **Chùm xúc tu:** Bắt đầu từ `Y ≈ +0.02 m`, rủ cong xuống tới `Y ≈ -0.26 m`, phần mũi hơi hếch vào trong tại `Z ≈ +0.34 m`.

---

## 4. KỸ THUẬT CHỐNG VỠ HÌNH, LỖI MESH & TỐI ƯU TEXTURE
### A. Chống vỡ hình học & lỗi hiển thị lưới (Geometry Integrity)
* **Watertight / Manifold Mesh:** Toàn bộ lưới kín hoàn toàn; tuyệt đối không có lỗ hở (open boundaries), không cạnh non-manifold, không mặt trùng lặp (duplicate faces) hay đỉnh rời (loose vertices).
* **Xây dựng đối xứng (Mirror Workflow):** Dựng 1 nửa dọc mặt phẳng `X = 0`, giữ **Clipping** tại trục giữa, sau khi hoàn thiện form tổng thể mới **Apply Mirror**. Điều này giữ tuyệt đối cân đối giữa 2 mắt, 2 vây hông, 2 thùy gáy và chùm xúc tu.
* **Quad-Dominant Topology:**
  * Đi lưới **Quads** đều dọc theo các vòng lặp của vòm mai lưng, bụng cong, đầu và vây hông (tối thiểu **20–24 segments** theo chiều dài thân và **16–20 segments** quanh chu vi mai). Cấm để N-gon (`> 4` cạnh) ở các bề mặt cong để tránh nhăn khi export tam giác hóa (triangulation).
  * Vây hông nên dựng lưới dày (không dùng mặt phẳng 1 lớp single-sided plane) để không bị tàng hình khi bật Backface Culling từ góc dưới lên.
* **Chống Z-fighting (Nhấp nháy bề mặt):**
  * **Mắt 2 lớp:** Không đặt 2 hình tròn đồng phẳng. Khối vòng đen cắm sâu vào hốc đầu đỏ `~0.008 m`, tròng trắng nhô cao hơn bề mặt vòng đen `~0.003–0.005 m` (hoặc cắt chung 1 lưới UV phẳng liền khối trên cùng 1 mặt cầu).
  * **Đốm vàng nhạt trên lưng:** Khuyên vẽ sắc nét trên **Texture UV** (vector export ở 2K) HOẶC cắt trực tiếp **Edge Loop / Inset** trên lưới mai lưng thay vì dán các tấm plane rời sát mặt lưng.
  * **Khớp đầu – thân – vây:** Cắm ngập nhẹ rìa sau đầu đỏ vào bên trong lõi mai vàng `~0.015–0.020 m` để không bao giờ lộ khe hở khi uốn lượn animation.
* **Pháp tuyến & Độ mượt (Normals & Smoothing):**
  * Chạy **Recalculate Normals Outside** trước khi xuất (bắt buộc kiểm tra Face Orientation sau khi Apply Mirror).
  * Áp dụng **Smooth Shading / Weighted Normals** cho mai, bụng, đầu, xúc tu và mắt; thêm **Edge Bevel 2 segments (`0.004 m`)** ở rìa vây hông để silhouette sắc mượt từ cả 6 góc nhìn.

### B. Chống vỡ Texture & Răng Cưa (Anti-Pixelation & UV Standard)
* **Phương án 1 — Khuyên dùng (Zero-Pixelation cho Unlit):**
  * **Tách UV sạch + Texture phẳng 2K (`2048 × 2048 px`)** vẽ các đốm vàng trên lưng bằng **Vector (SVG/Illustrator/Figma) rồi rasterize xuất PNG 24-bit lossless (sRGB)** để đảm bảo rìa đốm bầu dục cực sắc nét, không răng cưa và không cần cắt quá nhiều edge loop quanh đốm.
  * *(Phương án thay thế thuần hình học:* Dùng **Multi-Material / Vertex Color** cho 6 vùng lớn + tách mesh đốm bằng edge loop inset trực tiếp lên mai lưng — sắc nét vô hạn khi zoom sát.)*
* **Quy chuẩn UV Unwrapping:**
  * Chia tối thiểu **4 đảo UV tách biệt**: *(1) Mai lưng có đốm (trải phẳng theo góc Top-Down)*, *(2) Bụng dưới kem vàng*, *(3) Dải vây hông (mặt trên + dưới)*, *(4) Đầu, xúc tu & 2 mắt*.
  * Giấu đường cắt UV (Seams) vào **rãnh tiếp giáp giữa vây hông – thân** và **rãnh cổ giữa đầu đỏ – mai vàng**.
  * **UV Padding / Margin:** Tối thiểu **16 px** (ở độ phân giải 2K) hoặc **8 px** (ở 1K) chống lem màu (color bleeding) giữa đầu đỏ và mai vàng khi camera zoom ra xa.
  * **Texel Density:** Đồng đều toàn nhân vật (`≥ 10 px/cm`).
* **Cài đặt Shader trong Antigravity:**
  * Dùng **Unlit / MeshBasicMaterial**, tắt `castShadow = false` và `receiveShadow = false` nếu giữ đúng thẩm mỹ 2D phẳng không sáng tối.
  * Bật **Mipmaps**, chế độ lọc **Trilinear + Anisotropic Filtering 8x**, không gian màu **sRGB**.

---

## 5. POLYCOUNT, RIGGING, COLLISION & CẤU TRÚC EXPORT (PHẦN BỔ SUNG)
* **Ngân sách đa giác (Polycount Budget):**
  * **LOD0 (Chi tiết chuẩn):** `2,400 – 4,200 Triangles` (Mai + Bụng `~900–1,400 tris`, Đầu + Xúc tu `~800–1,400 tris`, Vây hông `~400–700 tris`, 2 Mắt `~300–700 tris`).
  * **LOD1 (Tối ưu tầm xa / bơi theo đàn):** `900 – 1,400 Triangles`.
* **Gợi ý hệ xương cơ bản nếu làm Animation bơi (`Armature_Cuttlefish`):**
  ```text
  Root_Bone                 (Tâm nhân vật)
  ├── Spine_01_Mantle       (Điều khiển nhún/phồng thân chính)
  │   ├── Fin_L_01 -> Fin_L_03   (3 xương dọc vây trái để gợn sóng)
  │   └── Fin_R_01 -> Fin_R_03   (3 xương dọc vây phải để gợn sóng)
  └── Head_Bone             (Điều khiển gật/xoay đầu & mắt)
      └── Tentacle_01 -> Tentacle_02  (2 xương uốn nhẹ chùm xúc tu khi bơi)
  ```
* **Va chạm vật lý (Collision Mesh):**
  * Dùng **01 Capsule hoặc Convex Hull đơn giản** (`UCX_Cuttlefish`: 10–14 mặt) bọc quanh khối đầu và thân chính; bỏ qua phần vây mỏng để tối ưu vật lý.
* **Cấu trúc phân cấp & Đặt tên (Hierarchy):**
  ```text
  Root_Cuttlefish                [Pos: 0,0,0 | Rot: 0,0,0 | Scale: 1,1,1]
  ├── SM_Cuttlefish              (Gộp 1 mesh duy nhất để giảm Drawcall: Đầu + Mắt + Mai + Vây + Bụng)
  └── UCX_Cuttlefish             (Collision ẩn - tùy chọn)
  ```
* **Định dạng File Xuất (Export Format):**
  * **Chính thức:** `.glb` (glTF Binary 2.0 — bật *Apply Modifiers*, *+Y Up*, *Normals*, *Vertex Colors / Materials*, *Embed Textures* và *Skinning* nếu có xương).
  * **Dự phòng:** `.fbx` (Scale `1.0`) và file gốc `.blend`.

---

## 6. CHECKLIST KIỂM TRA TRƯỚC KHI IMPORT VÀO ANTIGRAVITY
- [ ] Đối chiếu đủ 6 góc nhìn (Trước, 3/4, Cạnh 1/2, Trên xuống, Dưới lên, Sau) khớp form bản vẽ mẫu.
- [ ] Đã kiểm tra **góc Sau (Back View)** thấy đủ 2 thùy đỏ nhỏ ở hai bên đầu trên mai và chóp mũi xúc tu đỏ peeking bên dưới bụng.
- [ ] Bố trí các đốm bầu dục vàng nhạt bám sát **góc Trên xuống (Top-Down)**, không bị kéo giãn UV dọc sườn cong.
- [ ] Đã xóa sạch toàn bộ đèn, camera, mặt phẳng nền trắng và shadow plane trước khi xuất file.
- [ ] Chạy `Merge by Distance = 0.0001 m`, xác nhận 0 lỗ hở, 0 N-gon, 0 mặt ngược (đặc biệt sau khi Apply Mirror), 100% vây hông có độ dày kín.
- [ ] Kiểm tra mắt 2 lớp và điểm cắm đầu–thân không bị nhấp nháy Z-fighting hay hở khe.
- [ ] Đã **Apply All Transforms** (`Location 0`, `Rotation 0`, `Scale 1`) và đặt đúng Pivot (Swimming Center hoặc Grounded Bottom).
- [ ] Kiểm tra hiển thị dưới chế độ **Unlit / Flat** trên Antigravity: khớp đủ 7 mã HEX, đường viền vây sắc mượt, không răng cưa hoặc lem màu đốm lưng.