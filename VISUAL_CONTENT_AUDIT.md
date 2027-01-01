# Pixelle-Video · Kiểm toán hình ảnh cho Zayden Labs

31/12/2026 · Windows · `feature/agent-provider` · `848b054e4fae40dabc62ec58e960b573e83793ac` cộng working tree chưa commit.

**Tiến độ kiểm toán**

- [x] §1–6 · Nguồn, luồng, so sánh và mẫu MP4
- [x] §7–11 · Provider, workflow, template, chuyển động và tài sản
- [x] §12–18 · Nguồn ngoài, Agent, đồ họa, âm thanh, quyền và an toàn
- [x] §19–24 · Hiệu năng, lựa chọn, ví dụ và phạm vi thay đổi
- [x] §25–28 · Nghiệm thu, lộ trình, quyết định và giới hạn

**Quy ước bằng chứng**. VERIFIED_SOURCE là mã hiện tại và diff Git, VERIFIED_ARTIFACT là dữ liệu tệp có sẵn, VERIFIED_LOCAL_CAPABILITY là kiểm tra công cụ cục bộ, VERIFIED_DOCUMENTATION là tài liệu chính thức, ESTIMATED là suy tính, PROPOSED là đề xuất chưa triển khai, UNVERIFIED là chưa đủ căn cứ. Nhãn ở đầu nhóm áp dụng cho các dòng trong nhóm trừ ngoại lệ ghi riêng. Mốc dòng tính từ 1, không áp dụng cho phiên bản khác.

Đã đọc toàn văn `AGENT_PROVIDER_AUDIT.md` và `AGENT_PROVIDER_IMPLEMENTATION.md`. Dùng ký hiệu đường dẫn P = `pixelle_video/`, S = `pixelle_video/services/`, D = `pixelle_video/services/api_services/`, W = `web/pipelines/`, C = `web/components/`, K = `.venv/Lib/site-packages/comfykit/`. Đường dẫn rút gọn trong cùng hàng kế thừa thư mục vừa nêu.

## 1. Executive Summary — Quyết định sản xuất

**PROPOSED** · Cho video tiếp theo, giữ nguyên 10 câu đã tạo, gắn theo thứ tự 10 ảnh/clip có quyền sử dụng do biên tập viên chọn. Ưu tiên quay màn hình thật, sơ đồ tuyến đường, bảng đối chiếu và ví dụ có thể kiểm chứng. Thêm một lối nhập danh sách cảnh vào AssetBasedPipeline trước bước phân tích, dùng lại TTS, FrameProcessor và FFmpeg. Không yêu cầu VLM để giải thích các tệp chính người dựng đã chọn. Đồ họa đơn giản có thể là ảnh tĩnh nếu mỗi hình mang thông tin mới. Dừng phát triển sau khi làm được một Short và một bài demo ngang ổn định (§26).

**VERIFIED_SOURCE / VERIFIED_ARTIFACT** · Vấn đề hiện tại nằm ở nhánh static, nơi mẫu nhận cùng nền, tiêu đề và footer, không có ảnh hoặc clip theo cảnh. Codex hoàn thành đúng hợp đồng trả lời kể. Kiến trúc đã có bộ ghép video thật. Rào cản lớn là thiếu cách chỉ định chính xác clip nào minh họa câu nào mà không chạy phân tích và viết lại kịch bản. Một vấn đề độc lập là đuôi im lặng có sẵn trong từng MP3 (§16).

## 2. Verified Findings — Phạm vi kiểm chứng

- **VERIFIED_SOURCE** · 313 tệp tracked tại HEAD. Đã đối chiếu git status, diff với HEAD, cây hiện tại gồm cả module provider, SVG và tests chưa track. Các vị trí trong hai báo cáo trước có thể trượt dòng. Kiểm kê AST cả P, web, api, tests và ComfyKit cài sẵn, tìm chéo theo call site, tham số, filter, chuỗi, asset và workflow. Không đọc cấu hình bí mật. Tài liệu, ảnh minh họa trong docs/images, tài nguyên giao diện trong resources và ví dụ trong docstring không được tính như kết quả chạy.
- **VERIFIED_LOCAL_CAPABILITY** · Có remote upstream nhưng không có tracking ref upstream/main trong git branch -avv. Truy vấn chỉ đọc git ls-remote tới [ATH-MaaS/Pixelle-Video tại commit đối chiếu](https://github.com/ATH-MaaS/Pixelle-Video/tree/848b054e4fae40dabc62ec58e960b573e83793ac) trả HEAD và refs/heads/main đúng hash trên. main và origin/main cục bộ cũng cùng hash. Vì vậy có thể đối chiếu bản gốc bằng git show HEAD:path và git diff HEAD, không cần fetch hay checkout.
- **VERIFIED_ARTIFACT** · Từ đây V = `output/20261231_075347_3638/`. ffprobe trên V/final.mp4 đọc H.264 1080×1920, 1.684 frame, 56,160026 s video, AAC 24 kHz 56,189333 s, container 56,202669 s, 2.270.380 byte. Cây tệp của task khoảng 13,65 MB. V/metadata.json:1–28 và V/storyboard.json:1–156 khớp cấu hình Standard, giọng en-US-GuyNeural 1.0, BGM và workflow media trống. Mảng từ output/agent-verification.json:1 khớp hoàn toàn lời kể trong storyboard. Kết quả một lượt thành công, 9.035 input và 174 output, tổng hai lượt khi phát triển là số liệu lịch sử trong AGENT_PROVIDER_IMPLEMENTATION.md, không được đo lại.
- **UNVERIFIED** · Không chạy test có hiệu ứng phụ, suy luận, workflow, download hay benchmark. Không suy rộng từ một bản dựng tĩnh sang hiệu năng clip, tính sẵn sàng provider, quyền tài khoản hoặc khả năng đạt chất lượng xuất bản. Chỉ ghi tệp báo cáo.

## 3. Current Visual Architecture — Bản đồ nguồn

**VERIFIED_SOURCE** · Trong bảng, L = chạy cục bộ, không bắt buộc GPU rời, N = cần dịch vụ mạng của nhánh tương ứng, W = yêu cầu phụ thuộc máy chạy workflow, A = thay được ở biên adapter, R = nên tái dùng. Kết hợp các bảng §3, §6–11 và §16 cho đầy đủ hợp đồng. “Cảnh” của Standard là một StoryboardFrame, không phải một frame codec.

```mermaid
flowchart TD
 UI[Streamlit Home] --> Q[Quick Create]
 REST[FastAPI] --> Q
 Q --> G[Standard generate hoặc fixed]
 G --> T[LLMService hoặc tách câu]
 T --> V{Loại template}
 V -->|static| B[Storyboard]
 V -->|image hoặc video| P[Batch image_prompts]
 P --> B
 UI --> A[Custom Media]
 A --> X[VLM hoặc workflow phân tích]
 X --> S[VideoScript chọn asset ID]
 S --> B
 B --> F[FrameProcessor]
 F --> E[TTS trừ khi đã có audio]
 E --> H{Có image_prompt}
 H -->|có| M[MediaService]
 M --> K[ComfyKit]
 M --> D[APIProviderMediaService]
 K --> DL[Tệp hoặc URL]
 D --> DL
 H -->|không| C[HTMLFrameGenerator]
 DL --> C
 C --> PNG[Một PNG]
 PNG --> I[Ảnh lặp theo audio]
 PNG --> O[Overlay lên video rồi thay audio]
 I --> J[Concat và BGM]
 O --> J
 J --> OUT[MP4 và lịch sử]
 UI --> U[Digital Human, I2V, Action Transfer]
 U --> M
 U --> K
 DL -->|UI chuyên biệt| OUT
```

|Biên, nơi gọi → thành phần|Dữ liệu vào → ra, consumer và khả năng tái dùng|
|---|---|
|1. Lập nội dung · web/app.py:34–59 main → web/pages/1_🎬_Home.py:46–93 main → W/base.py:46–55 registry, W/standard.py:47–84 render|C/content_input.py:23–188,190–265 nhập đề tài/kịch bản, title, BGM, C/style_config.py:43–226,325–529,935–949 chọn TTS/template → video_params. L/R. Chưa có shot list do người dựng chỉnh từng cảnh.|
|2. Kịch bản · web/state/session.py:42–83 get_pixelle_video → P/service.py:182–222,254–301 PixelleVideoCore.initialize/generate_video_wrapper → P/pipelines/linear.py:35–122 PipelineContext, LinearVideoPipeline.__call__|text và kwargs → context qua các bước → VideoGenerationResult. StandardPipeline.generate_content/determine_title P/pipelines/standard.py:107–151 → P/utils/content_generators.py:48–172,230–288 → list[str] và title. S/llm_service.py:31–100 chọn text API hoặc Codex. L cho split, N cho Codex/remote API, A/R.|
|3. Storyboard · Standard.initialize_storyboard :212–276 hoặc AssetBased.initialize_storyboard P/pipelines/asset_based.py:434–539 → P/models/storyboard.py:23,59,83,95,137|StoryboardConfig + StoryboardFrame(index,narration,image_prompt,paths,duration) → Storyboard → xử lý, VideoGenerationResult. L/R. Không có timeline nhiều track, in/out clip, nguồn quyền, keyframe hoặc cue từ.|
|4. Prompt · Standard.plan_visuals :152–211 → P/utils/content_generators.py:290–395 generate_image_prompts, P/prompts/image_generation.py:54–116,120|Danh sách lời kể → JSON image_prompts tiếng Anh theo lô → prefix → zip theo vị trí. N/A. generate_video_prompts :396–492 và P/prompts/video_generation.py:102 có sẵn nhưng Standard video cũng dùng prompt ảnh.|
|5. Tạo media · S/frame_processor.py:197–315 → S/media.py:118–312 MediaService.__call__ → S/api_media.py:426–582 hoặc ComfyKit|Prompt, loại, kích thước, workflow, duration và tham chiếu → P/models/media.py:21–60 MediaResult(media_type,url,duration…) → frame. A, N/W. Ảnh đầu I2V có thể thêm job.|
|6. Truy xuất · FrameProcessor._download_media :464–494|file URI, path hoặc HTTP → tệp local dùng để compose, HTTPX. L/N/R có giới hạn §18. Không tìm thấy công cụ tìm stock, xếp hạng ứng viên, tra quyền hay cache theo nội dung.|
|7–8. Phân tích trước, chọn sau · W/asset_based.py:91–168,206–316,515–593 → P/pipelines/asset_based.py:166–300,321–433|File → mô tả C1/C2 §11 → VideoScript chọn ID → matched_asset. N/W/A. Standard chỉ gắn theo index. Không có thao tác chọn ứng viên thủ công từng cảnh.|
|9–11. Bố cục, chuyển động, chữ · S/frame_processor.py:317–444 → S/frame_html.py:385–474 HTMLFrameGenerator.generate_frame|title, narration, media, ext → PNG qua Chromium, truyền vào VideoService. L/R. Chuyển động chỉ còn nếu nhánh video mang clip riêng. Chữ gắn trên ảnh cả cảnh, không có track subtitle.|
|12. Đồng bộ · S/frame_processor.py:151–193,447–462 → S/tts_service.py:65–191,197–304 TTSService → S/video.py:300–504|Text → MP3 và thời lượng ffprobe → cắt/bù clip, thay audio. TTS N/W/A, ghép L/R. Chi tiết §16.|
|13–14. Mã hóa và hậu kỳ · S/video.py:108–254,514–754 VideoService → Standard.post_production/finalize :392–449|Segment H.264/AAC → concat, tùy chọn BGM, copy ra output_path. L/R. Không có pass chỉnh màu chung, cân loudness phát hành, chuyển cảnh hay tự đánh giá hình ảnh.|
|Lưu · P/utils/os_util.py:219–241,311–322 → S/persistence.py:90,200,305–406,458,553 → S/history_manager.py:48,83,135,178,206 và web/pages/2_📚_History.py:164,262,375|Task ID → frames, metadata.json, storyboard.json, final.mp4 và chỉ mục. L/R. Lưu metadata UI riêng bằng web/utils/history_persistence.py:33–84. Lưu lịch sử không bảo đảm khôi phục job dang dở.|

## 4. Original vs Modified Behavior — So sánh với upstream

**VERIFIED_SOURCE** · Ở hash trên đã có API media, RunningHub, ComfyUI, overlay và phân loại template. Git diff không đổi S/video.py, S/frame_processor.py, S/media.py, D/*, workflow hoặc các HTML khác. Nhánh static và câu lệnh PNG đã có ở HEAD:P/pipelines/standard.py:154–227 và HEAD:S/frame_html.py:440–462. Khác biệt đáng lưu ý:

|HEAD → working tree|Tác động|
|---|---|
|templates/1080x1920/static_default.html:238 nền CDN → static_sky.svg, S/frame_html.py:291–310,419–430 escape và bảo vệ context|Nền tĩnh chuyển nguồn. HTML chèn dưới dạng text nay hiển thị như chữ. Không mất chức năng quay animation.|
|P/pipelines/standard.py:152–211 so với HEAD:154–227, P/service.py:297–301, S/llm_service.py:31–100|Bỏ thay prefix trên cấu hình dùng chung, giữ logic sinh media, thêm snapshot provider. Không có đổi FFmpeg.|
|P/pipelines/asset_based.py:345–386 so với HEAD:350–392 và P/prompts/asset_script_generation.py:26–50|Dùng ID ánh xạ thay path, lỗi ID/thứ tự dừng thay vì đoán basename hoặc lấy file đầu. Có thể làm script cũ không hợp lệ.|
|S/api_media.py:548–578,599–631; W/digital_human.py:26–35,596–604,799–819|Codex mặc định không thử lại video bị kiểm duyệt, tránh khoản phí ngoài ý muốn. Nhánh copy dùng helper chung. Lỗi Agent không bật API dự phòng.|
|pyproject.toml:16, P/utils/tts_util.py:154–201, C/output_preview.py:66–92 và Home:60–93|Edge TTS 7.2.7 → 7.4.3. Bớt gate cho fixed static có title. Codex cần loopback. Chưa có A/B hai bản giọng đọc, không kết luận regression im lặng.|

## 5. Static Video Root-Cause Analysis — Vì sao chỉ thấy chữ thay đổi

**VERIFIED_ARTIFACT** · So sánh RGB 10 tệp V/frames/01_composed.png…10_composed.png với cảnh 1 bằng ImageChops.difference. Hợp các bounding box khác biệt nằm trong x=[87,994), y=[845,1105), tối đa **11,4% diện tích**. Đây là vùng bao thay đổi, không phải 88,6% pixel trống. Trên và dưới giữ nguyên trang trí, tiêu đề và thương hiệu. V/storyboard.json:18–34,38–150 có media_workflow, image_prompt và các đường dẫn ảnh/video nguồn rỗng. Các đoạn vẫn có composed_image_path riêng.

**VERIFIED_SOURCE** · Kiểu do tên static_ xác định, P/utils/template_util.py:389–427. Standard.plan_visuals:152–211 chủ ý đặt None cho cả dãy prompt. S/frame_processor.py:77–114 chỉ gọi media khi image_prompt khác None. Gán một workflow nhưng giữ static không đổi điều kiện này. Ngược lại đổi sang image_ mà không có provider hợp lệ có thể lỗi khi resolve. S/frame_html.py:461–466 chỉ chụp một thời điểm. S/video.py:641–667 lặp đúng ảnh đó đến hết tiếng. Không có flag chuyển động đang bị tắt. Không phải giới hạn tối đa của Pixelle.

- **Template** · static_default.html:17–60,112–161,236–279 căn giữa, padding lớn, tiêu đề lặp, khối chữ và footer mặc định. Không có slot minh họa biến theo nội dung. CSS và font CJK ưu tiên làm khoảng cách nhìn rộng. Có thể đổi footer trong UI (§17).
- **Prompt** · P/prompts/topic_narration.py:37 yêu cầu dấu câu Trung Quốc bên trong câu và bỏ dấu cuối dù :22–34 yêu cầu đúng ngôn ngữ. Đầu ra đã chứa ？ ở 1,5,7 và ， ở 2,4,6,10 trước render. Có khoảng trắng ASCII sau ký tự toàn chiều rộng. Không có chuẩn hóa locale ở P/utils/content_generators.py:135–170. **Không thấy khoảng trắng thực quanh dấu ’** trong who’s tại V/storyboard.json:64. Lỗi nhận thấy có thể do glyph, font hoặc tracking, chưa xác định riêng được. Không áp đổi apostrophe hàng loạt.
- **Nhịp** · Khoảng dừng đã có trong audio từng cảnh (§16). Điểm nối là hard cut. Nội dung hình không tiến triển vì không có shot plan, không có đối tượng hay dữ liệu thay đổi ngoài text. Đổi model text không tự sửa được.

## 6. Production Mode Comparison — Đường chạy

**VERIFIED_SOURCE** · Nhãn tại web/i18n/locales/en_US.json:16–17,348,391–394. W/standard.py:36–84 có tên UI quick_create, khác tên registry core standard. C/output_preview.py:43–168 dựng lại kwargs rồi gọi generate_video mặc định standard. Custom Script không phải CustomPipeline. Custom Media chính là UI của AssetBased.

|Chế độ, điểm vào và kiểm tra|Kịch bản, cảnh, media, thời gian và đầu ra|
|---|---|
|Quick Create → AI Creation · C/content_input.py:31–109, C/output_preview.py:66–92|generate, text bắt buộc, UI tối đa 30 cảnh. LLM tạo N narration, title nhập hoặc auto, template chọn ở C/style_config.py:325–529. Video template kiểm tra workflow. Dùng luồng A dưới đây.|
|Quick Create → Custom Script · cùng tệp :63–77, P/pipelines/standard.py:107–150|fixed tách paragraph/line/sentence, n_scenes bị bỏ qua. Thiếu title vẫn gọi LLM. Fixed + title + static không cần LLM. Image/video vẫn tạo prompt.|
|Batch · C/content_input.py:110–188, C/output_preview.py:225–351 → web/utils/batch_manager.py:38–151 SimpleBatchManager.execute_batch|Kiểm tra topic và cấu hình chung. Tuần tự mỗi topic generate, dùng prefix + topic hoặc topic làm title, progress và kết quả/lỗi riêng, mỗi video qua A. Không phải batch ghép nhiều chủ đề thành một phim.|
|Python custom · P/service.py:214–220, P/pipelines/custom.py:82,187–257,319–377|Dùng khi truyền pipeline=custom. Tách theo dòng, luôn sinh title, điều kiện prompt chỉ cho image. Tái dùng frame processor, concat, persistence. Không suy diễn hỗ trợ video chỉ vì có log loại video.|
|Custom Media · W/asset_based.py:475–593|Kiểm tra cấu hình, upload và nguồn phân tích, tạo AssetBasedPipeline riêng, qua B. Title để trống được, thời lượng nhập là mục tiêu. Mẫu gắn cứng.|
|Digital Human Broadcast · W/digital_human.py:139–333,435–519,528–635,645–653,703–764,799–863|Kiểm tra nhân vật, hàng hóa và copy/tiêu đề theo digital/customize. TTS tùy nhánh, ảnh ghép API/kit, nếu thiếu copy có thể tạo tiếng Trung qua _promotion_copy hoặc lấy texts từ workflow. API video có thể dùng audio driving. Clip do backend trả về, không có vòng storyboard tiêu chuẩn.|
|Image To Video · W/i2v.py:63–208,213–320|Chọn workflow, kiểm ảnh/prompt, gửi image_path + prompt cho API hoặc image/prompt cho kit. Nhà cung cấp quyết định chuyển động và duration theo options. Không dựng lời đọc hay HTML theo cảnh.|
|Action Transfer · W/action_transfer.py:72–132,181–284,289–417|Ảnh, video mẫu, prompt. MoviePy VideoFileClip:122–123 đọc duration lấy phần nguyên. API nhận first_clip_path/reference_image_path hoặc kit nhận video,image,prompt,second. Không có motion transfer local bằng MoviePy.|
|REST · api/app.py:127–135; api/routers/video.py:90–176,181–289; api/schemas/video.py:21–85|/api/video/generate/sync hoặc async → Standard, template cần cho size, generate/fixed, n_scenes giới hạn 20 trong schema. Không thấy nhận manifest. api/dependencies.py:58–80 giới hạn Codex local. Truyền không hoàn toàn giống WebUI, kiểm tra riêng tts_workflow và tts_inference_mode.|
|REST nguyên tử · api/routers/{content.py:42,82,120; image.py:27–58; frame.py:29–87; resources.py:39–200; tts.py:28–93; files.py:28}|Sinh lời/prompt/title, ảnh qua media, render **một** frame, danh mục workflow/template/BGM, giọng đọc và phục vụ tệp. Không có route stock hay editor. /api/image/generate kiểm tra loại kết quả sau gọi. Không xem đây là endpoint video hoàn chỉnh.|

**A · Standard, gồm các lần chạy batch**

```mermaid
sequenceDiagram
 participant U as UI hoặc API
 participant P as Standard
 participant L as LLM
 participant F as FrameProcessor
 participant M as Media
 participant V as Chromium và FFmpeg
 U->>P: text, mode, title, template, options
 alt generate
 P->>L: N lời kể trong một yêu cầu
 else fixed
 P->>P: split script
 end
 opt Thiếu title và cần viết
 P->>L: title
 end
 opt image hoặc video
 P->>L: image_prompts theo lô
 end
 P->>P: Storyboard theo thứ tự
 loop Mỗi cảnh
 P->>F: frame
 F->>F: TTS và probe
 opt Có prompt
 F->>M: tạo media, có thể thêm ảnh đầu
 M-->>F: file hoặc URL
 end
 F->>V: chụp PNG
 alt video
 V->>V: scale + overlay + thay audio
 else static hoặc ảnh
 V->>V: lặp PNG theo audio
 end
 end
 P->>V: concat, BGM nếu chọn
 P-->>U: MP4, metadata, storyboard
```

**B · AssetBased**

```mermaid
sequenceDiagram
 participant U as Custom Media
 participant A as AssetBased
 participant X as VLM hoặc kit
 participant L as LLM
 participant F as TTS và FrameProcessor
 U->>A: assets, intent, duration
 loop Từng file hợp lệ
 A->>X: phân tích
 X-->>A: mô tả
 end
 A->>L: mô tả và ID
 L-->>A: VideoScript
 A->>A: kiểm tra ID và đặt image_prompt=None
 loop Mỗi cảnh
 A->>F: TTS từng câu, concat, probe
 opt Chọn animate ảnh
 A->>A: API I2V, có thể dùng tail trước
 end
 A->>F: paths có sẵn và audio
 end
 A-->>U: concat, lưu và trả context
```

**C · Các UI sinh clip trực tiếp**

```mermaid
sequenceDiagram
 participant U as UI chuyên biệt
 participant T as Copy và TTS
 participant M as MediaService hoặc kit
 participant H as History
 opt Digital Human
 U->>T: copy hoặc tiêu đề
 opt Cần ghép ảnh sản phẩm
 U->>M: ảnh nhân vật và sản phẩm
 end
 T-->>U: lời hoặc audio theo nhánh
 end
 alt I2V
 U->>M: ảnh + prompt
 else Action Transfer
 U->>M: clip + ảnh + prompt
 else Digital Human
 U->>M: nhân vật và input theo adapter
 end
 M-->>U: clip hoặc URL tải
 U->>H: lưu thông tin theo nhánh
```

Không có scheduler transition, subtitle HTML hay ghép BGM chung trong C. Tệp upload, bản ghép, audio và clip tùy nhánh tại W/i2v.py:257–351, action_transfer.py:346–449, digital_human.py:519–889. **Retry/hủy** · Standard.produce_assets:277–391 có semaphore/gather riêng RunningHub, còn lại tuần tự. Retry ở từng thao tác §7–9,16. api/routers/tasks.py:79 → api/tasks/manager.py:105–150,209–235 hủy future, không chứng minh dừng FFmpeg đang block, thread hoặc job vendor. Không thấy resume scene tự động trong các vòng trên. Replay JSON ở tests/verify_agent_video.py:84–100 chỉ dành cho ca kiểm tra.
## 7. Media Provider Inventory — Danh mục adapter

**VERIFIED_SOURCE** · Bảng mô tả điều mà ứng dụng gửi, không chứng nhận dịch vụ còn bán model, giá hay quyền sử dụng. C/settings.py:24–365,370 trở đi → P/config/schema.py:32–126, config.example.yaml:21–50 → S/api_media.py:667–701 → D/config.py:22–49 (khóa theo nhà cung cấp, base URL, local_proxy, print_model_input). Chọn qua C/style_config.py:325–529,641–949 hoặc W/api_workflows.py:58,125,163–267 lọc khả năng cho UI chuyên biệt §6. Danh mục hiện ra không chứng minh tài khoản đã được cấp quyền.

MediaService S/media.py:118–137,207–225 định tuyến api/provider/model. S/api_media.py:23–62,382–459 list_workflows/resolve_workflow/__call__ phân loại theo catalog. _generate_image:469–509 gọi D/image_client.py:93,119–151,193,218,250,261 trong thread, truyền prompt, **image_paths** số nhiều, model, save_dir, session_id mặc định pixelle, ratio, resolution. Chỉ image_path đơn không tương đương. Không chuyển steps/seed/negative prompt vào đường ảnh này. Lấy paths[0], chuyển sang đích nếu được yêu cầu. _generate_video:511–582 cần ảnh/clip/reference trừ T2V, first_clip độc lập chỉ DashScope. D/video_client.py:95,176–225,231–330 dispatch theo model.

|Nhánh N/A · gốc cấu hình mẫu|Hợp đồng thực tế và điểm cần lưu ý|
|---|---|
|OpenAI · https://api.openai.com/v1 · key|D/image_gpt.py:31–46,65–143 OpenAI.images.generate gpt-image-2, text hoặc tối đa 6 ảnh mã hóa qua extra_body.image_url, n=1, size, timeout 300 s, b64 hoặc URL → PNG. Vòng max_attempts=10 có break sau lỗi, không đảm bảo 10 lần. Tương thích extra_body cần kiểm tra từng endpoint.|
|Volcengine ARK · https://ark.cn-beijing.volces.com/api/v3 · key|D/image_seedream.py:43–76,78–144,188–211,223–237 dùng OpenAI images.generate, text/tham chiếu, doubao-seedream-5-0-260128, 4-5-251128, 4-0-250828, timeout 120 s → file ảnh. D/video_seedance.py:21–42,47,80–129,144–171 Bearer POST /contents/generations/tasks 120 s, GET theo ID 30 s, tối đa 120 vòng cách 5 s, tải 120 s, text/first frame, seed, watermark, generate_audio.|
|DashScope · https://dashscope.aliyuncs.com/api/v1 · key SDK|D/image_dashscope.py:94–123,136–178 ImageGeneration.call wan2.7-image/-pro, wan2.6-t2i, generate/edit theo model, n=1, watermark False → URL tải. D/video_dashscope.py:80–111,127,223,259,290,325,355,378,405,477–567 VideoSynthesis.call và wait, Wan/HappyHorse, nhiều loại reference, edit và audio theo model, retry mạng ở thao tác được bọc (5), GET 120 s. Không suy ra deadline tổng từ timeout download.|
|Kling · https://api-beijing.klingai.com · access/secret → JWT|D/video_kling.py:24,39–49,65–90,102–122,153–242,265–334,344–380 POST /v1/videos/text2video hoặc image2video 300 s, GET ID 30 s, 120 vòng cách 5 s, tải 600 s, retry total=3 cho cả POST/GET 502–504. Rủi ro submit lại. Có sound theo model, không thấy chuyển seed ở D/video_client.py:279–306.|

**Catalog video** · S/api_media.py dòng ghi ngay sau tên. Cột adapter chỉ là khai báo của Pixelle, ô trống hoặc ? là chưa khai báo, * chưa xác minh. Không đồng nhất native_audio với lip-sync. Đầu ra file clip, thường MP4. Chỉ clip đầu cho một cảnh. Không có giao diện lấy nhiều biến thể để chấm điểm.

|Model:dòng|adapter_ability_types|Giây|Độ phân giải / tỷ lệ / fps|
|---|---|---|---|
|wan2.7-t2v:65|text_to_video, native_audio|2-15|720P,1080P / 16:9,9:16,1:1,4:3,3:4 / 30|
|happyhorse-1.0-t2v:85|text_to_video, native_audio|3-15|720P,1080P /  / 24|
|wan2.7-i2v:103|first_frame_i2v, audio_driven_i2v|2-15|720P,1080P / 16:9,9:16,1:1,4:3,3:4 / 30|
|wan2.7-videoedit:130|action_transfer, video_editing|2-10|720P,1080P / 16:9,9:16,1:1,4:3,3:4 / 30|
|wan2.7-r2v:150|reference_to_video, digital_human, voice_reference|2-10|720P,1080P / 16:9,9:16,1:1,4:3,3:4 / 30|
|wan2.6-i2v-flash:176|first_frame_i2v|2-15|720P,1080P / 16:9,9:16,1:1,4:3,3:4 / 30|
|happyhorse-1.0-i2v:196|first_frame_i2v, native_audio|3-15|720P,1080P /  / 24|
|happyhorse-1.0-video-edit:212|action_transfer, video_editing|3-15|720P,1080P /  / 24|
|happyhorse-1.0-r2v:231|reference_to_video, digital_human|3-15|720P,1080P / 16:9,9:16,3:4,4:3,1:1 / 24|
|kling-v3:256|text_to_video, first_frame_i2v, native_audio|3-15|720P,1080P / 16:9,9:16,1:1 / ?|
|kling-v2-6:283|text_to_video, first_frame_i2v, native_audio|[5, 10]|720P,1080P / 16:9,9:16,1:1 / ?|
|kling-v2-5-turbo:302|text_to_video, first_frame_i2v|[5, 10]|720P,1080P / 16:9,9:16,1:1 / ?|
|doubao-seedance-2-0-260128:320|text_to_video, first_frame_i2v, native_audio|2-12|720p,1080p / 16:9,4:3,1:1,3:4,9:16,21:9,adaptive / ?|
|doubao-seedance-2-0-fast-260128:338|text_to_video, first_frame_i2v, native_audio|2-12|720p,1080p / 16:9,4:3,1:1,3:4,9:16,21:9,adaptive / ?|
|seedance-1-0-pro:356|first_frame_i2v|?*| /  / ?|
|seedance-1-0-lite:366|first_frame_i2v|?*| /  / ?|

S/api_media.py:707–755 quy đổi chiều ngang/dọc/vuông về 16:9/9:16/1:1, ảnh theo cạnh lớn 3600/2000 → 4K/2K, còn lại 1080P, video mặc định 1080P/p. Duration nguyên chọn gần nhất hoặc clamp khi có ràng buộc đã xác minh, nhánh dự phòng 5/10 ở ngưỡng 8 cho DashScope/Kling, ngoại lệ theo model. :769–814 chuyển option theo backend, có negative prompt, audio, tham chiếu, seed tùy nhánh. Không suy từ option chung ra hỗ trợ từng model. D/image_processor.py:140–215 tải ảnh retry tối đa 3, timeout kết nối/đọc 10/30, :264–353 policy + OSS khi cần. Tham chiếu giúp định hướng style/nhân vật, không khóa đồng nhất. Không thấy control alpha, multi-output, seed ảnh API hay bảo đảm continuity. Khả năng vendor ngoài adapter **UNVERIFIED**.

Đầu ra qua _save_dir:702 và MediaResult. Chủ yếu kiểm tra phản hồi/path, thiếu giải mã thử, cache theo hash và hủy vendor thống nhất. Lỗi inspection có thể viết lại prompt :548–665 (mặc định API một lần, Codex không tự thử lại). Timeout polling chưa tính thời gian request. Thread giải phóng event loop, không triệt tiêu chi phí backend khi hủy. Laptop chỉ cần mạng, CPU giải mã và đĩa. **PROPOSED** · Nếu thêm model sinh mới, mở catalog, factory và client tương ứng ở trên, giữ MediaResult. Với stock, cần trả nhiều ứng viên trước khi chọn nên tách retrieval ở §22.

## 8. ComfyUI and Workflow Audit — Ranh giới thực thi

**VERIFIED_SOURCE** · P/utils/workflow_util.py:31–57, S/media.py:94,229–312 và S/comfy_base_service.py:70,133,172–234 tìm theo thư mục/prefix, resolve backend, lấy path JSON hoặc ID. Truyền prompt, width, height, duration, negative_prompt, steps, seed, cfg, sampler khi có rồi update params. Lưu ý image_path formal tại :132,219 không tự đi vào workflow_params:232–255. Cần đối chiếu tên input trong graph và caller từng UI, không mặc định mọi I2V hoạt động. kit.execute trả kết quả, lấy videos/images đầu, lỗi hoặc rỗng phải kiểm tra.

K/executor.py:39,250,330 ComfyKit.execute/execute_json điều phối. K/comfyui/workflow_parser.py:47–56,62,79,166,188,274,315 đọc node ID, class_type, _meta.title, $param.field, ! bắt buộc, ~ upload, $output.name. K/comfyui/base_executor.py:110,134,162,201,230,261 chuẩn bị mapping. http_executor.py:19,51,154 và websocket_executor.py:167 giao tiếp với server tự quản (có thể khác máy). runninghub_executor.py:16–35,65,134,205,263,317,384 lấy graph theo ID, chuyển nodeId/fieldName, xử lý seed ngẫu nhiên, upload, chờ, lấy kết quả. Mặc định constructor retry_count 3, timeout None có thể chờ vô hạn nếu không override. runninghub_client.py:122,175,229,265,296 là lớp mạng. Kit có thể chuyển dữ liệu ra ngoài và tải kết quả. Không thấy tự cài checkpoint hay tự gọi text LLM cho mỗi lần compose.

|workflows/selfhost/|class_type duy nhất:dòng|Model khai báo:dòng|Tiêu đề/marker:dòng|
|---|---|---|---|
|analyse_image.json|LoadImage:6, easy showAnything:19, AILab_QwenVL:39, ImageResize+:57|Qwen3-VL-8B-Instruct:26|\$image.image:8, Show Any:21, QwenVL:41, 🔧 Image Resize:59|
|analyse_video.json|VHS_LoadVideo:13, easy showAnything:26, AILab_QwenVL:46, ImageResize+:64|Qwen3-VL-8B-Instruct:33|\$video.video:15, Show Any:28, QwenVL:48, 🔧 Image Resize:66|
|image_flux.json|KSampler:27, CLIPTextEncode:43, ConditioningZeroOut:55, FluxGuidance:68, SaveImage:81, VAEDecode:97, easy int:106, EmptyLatentImage:132, PrimitiveStringMultiline:141, DualCLIPLoader:153, UNETLoader:163, VAELoader:172|clip_l.safetensors:148, t5xxl_fp8_e4m3fn.safetensors:149, flux1-dev.safetensors:160, ae.safetensors:170|KSampler:29, CLIP Text Encode (Prompt):45, ConditioningZeroOut:57, FluxGuidance:70, Save Image:83, VAE Decode:99, \$width.value:108, \$height.value:117, Empty Latent Image:134, \$prompt.value!:143, DualCLIPLoader:155, Load Diffusion Model:165, Load VAE:174|
|image_nano_banana.json|GeminiImageNode:11, PrimitiveStringMultiline:20, SaveImage:33|gemini-2.5-flash-image-preview:8|Google Gemini Image:13, \$prompt.value!:22, Save Image:35|
|image_qwen.json|KSampler:27, CLIPTextEncode:40, VAEDecode:69, UNETLoader:79, CLIPLoader:90, VAELoader:99, EmptySD3LatentImage:116, SaveImage:129, LoraLoader:148, ModelSamplingAuraFlow:161, easy int:170|qwen_image_fp8_e4m3fn.safetensors:76, qwen_2.5_vl_7b_fp8_scaled.safetensors:86, qwen_image_vae.safetensors:97, Qwen-Image-Lightning-4steps-V1.0.safetensors:136|KSampler:29, \$prompt.text:42, CLIP Text Encode (Negative Prompt):55, VAE Decode:71, Load Diffusion Model:81, Load CLIP:92, Load VAE:101, EmptySD3LatentImage:118, Save Image:131, Load LoRA:150, ModelSamplingAuraFlow:163, \$width.value:172, \$height.value:181|
|tts_edge.json|EdgeTTS:18, PrimitiveStringMultiline:27, SaveAudioMP3:42, easy showAnything:55, easy float:73|?|Edge TTS 🔊:20, \$text.value!:29, Save Audio (MP3):44, Show Any:57, \$voice.value:66, \$speed.value:75|
|tts_index2.json|Text _O:6, IndexTTS2BaseNode:33, SaveAudioMP3:48, VHS_LoadAudioUpload:59|?|\$text.text!:8, Index TTS 2 - Base:35, Save Audio (MP3):50, \$ref_audio.audio:61|
|video_wan2.1_fusionx.json|KSampler:27, CLIPTextEncode:43, VAEDecode:72, VHS_VideoCombine:94, UNETLoader:104, CLIPLoader:115, VAELoader:124, EmptyHunyuanLatentVideo:142, ModelSamplingSD3:155, PrimitiveStringMultiline:164, easy int:173|wan-fusionx/WanT2V_MasterModel.safetensors:101, umt5_xxl_fp8_e4m3fn_scaled.safetensors:111, wan_2.1_vae.safetensors:122|KSampler:29, CLIP Text Encode (Positive Prompt):45, CLIP Text Encode (Negative Prompt):58, VAE Decode:74, Video Combine 🎥🅥🅗🅢:96, Load Diffusion Model:106, Load CLIP:117, Load VAE:126, EmptyHunyuanLatentVideo:144, Shift:157, \$prompt.value!:166, \$width.value:175, \$height.value:184|

Trong workflows/runninghub/ mỗi tệp sau có đuôi .json, dòng 2–3 là tham chiếu, không đủ kiểm toán graph từ xa.

|Nhóm|Tên tệp không đuôi|
|---|---|
|Phân tích|analyse_image, video_understanding|
|Ảnh|image_Z-image, image_flux, image_flux2, image_qwen, image_qwen_chinese_cartoon, image_sd3.5, image_sdxl|
|Clip|i2v_LTX2, video_Z_image_wan2.2, video_qwen_wan2.2, video_wan2.1_fusionx, video_wan2.2|
|Nhân vật|af_scail, digital_combination, digital_customize, digital_image|
|Giọng|tts_edge, tts_index2, tts_spark|

**Cảnh báo** · video_understanding khác prefix analyse_video mà W/asset_based.py:220–228,277–292 và S/video_analysis.py:118 dùng. Có nguy cơ lọt vào danh mục video_ và thiếu trong phân tích. Graph analyse_* tự quản có VLM thật. CLIPTextEncode là conditioning, không phải sinh kịch bản. GeminiImageNode khiến selfhost chưa đủ chứng minh offline. Các node VHS, easy, AILab, IndexTTS, ImageResize+ phải có trên server. Phiên bản node, tải ẩn, quyền và chi phí graph từ xa **UNVERIFIED**. Có thể bỏ toàn bộ kit bằng static + Edge, API trực tiếp hoặc lối local §23. Chọn JSON selfhost cần server tương thích. **ESTIMATED** · Một mô hình 8B ở 1 byte/tham số đã cần khoảng 8 GB chỉ riêng trọng số. Với 16 GB chung Windows, Chromium và iGPU, tải thêm encoder/VAE, activation đặc biệt video có thể paging/OOM. CPU hoặc offload khả thi tùy node, chưa đo, không nên đặt trên đường sản xuất hàng ngày.

## 9. Template Engine Audit — Kiểm kê và 13 kết luận

**VERIFIED_SOURCE** · P/utils/template_util.py:33,91,121,250,316,389–427,457 nhận diện theo thư mục kích thước, tiền tố và placeholder. C/style_config.py:517–610,641–677 preview và tham số. Đọc bảng theo đường dẫn templates/ + cột đầu. 1080×1080 = 1:1, 1080×1920 = 9:16, 1920×1080 = 16:9. Số là dòng đầu tương ứng. Dấu – là không tìm thấy thuộc tính đó, không bảo đảm không có nguồn gián tiếp. Mọi mẫu xuất một PNG. title là tiêu đề, text là cả lời kể, subtitle trong book là trường trình bày. author/describe/brand/signature là vùng nhận diện, không phải caption định thời.

|Tệp|Tham số và vị trí trong HTML|object-fit|Host ngoài|Script/hiệu ứng|Font khai báo|
|---|---|---|---|---|---|
|1080x1080/`image_minimal_framed.html`|title:89, image:94, text:99|contain:61|–|–|PingFang SC:15|
|1080x1920/`asset_default.html`|title:143, text:151, image:159|contain:46|–|<script:156|PingFang SC:19|
|1080x1920/`image_blur_card.html`|image:33, title:187, text:193, author:200, describe:202, brand:205|cover:85|fonts.googleapis.com:10, fonts.gstatic.com:11|–|Noto Sans SC:20, Ma Shan Zheng:64, ArtisticFont:101|
|1080x1920/`image_book.html`|image:24, title:107, subtitle:108, text:115, author:116|–|fonts.googleapis.com:10, fonts.gstatic.com:11|–|Noto Sans SC:20, Liu Jian Mao Cao:96|
|1080x1920/`image_cartoon.html`|title:8, image:252, text:257|contain:130|lmg.jj20.com:20|–|Comic Sans MS:14|
|1080x1920/`image_default.html`|title:473, image:496, text:510, author:527, describe:529, brand:532|cover:191|–|<svg:503|PingFang SC:18|
|1080x1920/`image_elegant.html`|title:587, image:611, text:622|cover:247|–|–|PingFang SC:18, Georgia:378|
|1080x1920/`image_excerpt.html`|image:123, title:123, text:131, author:135, signature:138|contain:45|fonts.googleapis.com:11, fonts.gstatic.com:12|–|Noto Serif SC:31, Ma Shan Zheng:70, Liu Jian Mao Cao:113|
|1080x1920/`image_fashion_vintage.html`|title:149, image:156, text:163|cover:93|–|–|PingFang SC:15, Brush Script MT:130|
|1080x1920/`image_full.html`|image:31, title:151, text:152, author:158, describe:160, brand:163|–|fonts.googleapis.com:10, fonts.gstatic.com:11|–|Noto Sans SC:20, Ma Shan Zheng:51, ArtisticFont:66|
|1080x1920/`image_healing.html`|image:35, title:132, text:136, signature:139, index:141|–|fonts.googleapis.com:11, fonts.gstatic.com:12|<script:140|Noto Serif SC:31, Ma Shan Zheng:66, Liu Jian Mao Cao:99|
|1080x1920/`image_health_preservation.html`|image:59, title:105, text:109, signature:111|–|–|–|Microsoft YaHei:21, SimSun:82, Liu Jian Mao Cao:95|
|1080x1920/`image_life_insights.html`|title:129, image:136, text:143|cover:97|fonts.googleapis.com:7, fonts.gstatic.com:8|–|Noto Sans SC:22, Ma Shan Zheng:44, ZCOOL KuaiLe:122|
|1080x1920/`image_life_insights_light.html`|title:213, image:219, text:225, author:228|contain:158|fonts.googleapis.com:10, fonts.gstatic.com:11|–|Noto Sans SC:23, Liu Jian Mao Cao:184|
|1080x1920/`image_long_text.html`|image:24, title:103, text:106, author:109|–|fonts.googleapis.com:10, fonts.gstatic.com:11|–|Noto Sans SC:20, Liu Jian Mao Cao:93|
|1080x1920/`image_modern.html`|accent_color:17, title_font_size:179, title:509, image:531, text:548, author:558, describe:560, brand:563|cover:232|–|<svg:505|PingFang SC:18|
|1080x1920/`image_neon.html`|title:8, image:898, text:912, author:924, describe:926, brand:928|cover:542|–|@keyframes:214, <svg:904|PingFang SC:26|
|1080x1920/`image_psychology_card.html`|title:86, image:91, text:92|contain:59|–|–|PingFang SC:15|
|1080x1920/`image_purple.html`|title:652, image:674, text:691, author:701, describe:703, brand:706|cover:351|–|<svg:648|PingFang SC:18|
|1080x1920/`image_satirical_cartoon.html`|image:31, title:134, author:140, describe:142, brand:145|–|fonts.googleapis.com:10, fonts.gstatic.com:11|<script:154|Noto Sans SC:20|
|1080x1920/`image_simple_black.html`|title:130, image:131, author:136, describe:138, brand:141|–|fonts.googleapis.com:10, fonts.gstatic.com:11|–|Noto Sans SC:20|
|1080x1920/`image_simple_line_drawing.html`|text:137, image:139, author:144, describe:146, brand:149|–|fonts.googleapis.com:10, fonts.gstatic.com:11|–|Noto Sans SC:20|
|1080x1920/`static_default.html`|background:238, title:254, text:262, author:270, describe:271, brand:274|cover:35|–|–|PingFang SC:17, Georgia:168|
|1080x1920/`static_excerpt.html`|title:116, text:121, author:125, signature:128|–|fonts.googleapis.com:11, fonts.gstatic.com:12|–|Noto Serif SC:31, Ma Shan Zheng:61, Liu Jian Mao Cao:104|
|1080x1920/`video_default.html`|title:169, text:174, author:180, describe:181, brand:184|–|–|<script:189|PingFang SC:19|
|1080x1920/`video_healing.html`|title:145, text:149, signature:152, index:154|–|fonts.googleapis.com:11, fonts.gstatic.com:12|<script:153|Noto Serif SC:31, Ma Shan Zheng:75, Liu Jian Mao Cao:108|
|1920x1080/`image_book.html`|image:29, title:172, text:183, author:189|–|fonts.googleapis.com:9, fonts.gstatic.com:10|@keyframes:57, <script:192|-apple-system:26, ZCOOL XiaoWei:142, Liu Jian Mao Cao:162|
|1920x1080/`image_film.html`|title:185, image:188, text:192, author:199, describe:201, brand:204|contain:71|–|–|Inter:26|
|1920x1080/`image_full.html`|image:36, title:174, text:175, author:181, describe:183, brand:186|–|fonts.googleapis.com:11, fonts.gstatic.com:12|–|Noto Sans SC:31, Ma Shan Zheng:71, ArtisticFont:87|
|1920x1080/`image_ultrawide_minimal.html`|title:179, image:186, text:192|cover:139|–|–|Inter:24|
|1920x1080/`image_wide_darktech.html`|title:280, text:281, image:288|cover:195|–|–|Inter:24|

**Cách dùng bố cục** · Đọc các khối HTML ở dòng bảng trên cùng CSS liền trước. image_* là nền/khung ảnh tĩnh, nhóm card, minimal_framed, cartoon, default, elegant, fashion_vintage, life_insights, modern, neon, psychology, purple và film bố trí khối ảnh với vùng chữ riêng hoặc phủ lên ảnh. full dùng nền tràn với chữ phủ, book/excerpt/long_text/healing/health_preservation nhấn vùng đọc trên nền. Nhóm simple_black và satirical_cartoon thiếu text, simple_line_drawing thiếu title. Ngang wide_darktech đặt chữ trước khối ảnh, ultrawide_minimal chia vùng title, ảnh và text. static_* dùng nền trang, không có slot ảnh cảnh. video_* để lớp clip bên dưới title, text và footer. video_default:189 trở đi có JS dàn chữ, video_healing:153–159 xử lý title theo index. asset_default:35–52,143–171 dùng contain, JS gắn img nếu imageUrl có giá trị. Kiểm tra riêng clip §11.

1. S/frame_html.py:62–76,114–175,176–273,291–310,313–383,385–474 HTMLFrameGenerator phân tích DSL, escape, tạo HTML tạm, URI local, viewport theo mẫu, đợi networkidle và chụp **một lần** mỗi lần render thành công.
2. Không seek theo thời gian. Có thử lại khi tạo page lỗi, không phải capture sequence. Browser dùng lại theo event loop, page được đóng, dọn tệp tạm, launch có --disable-gpu và --no-sandbox.
3. CSS chạy tại thời điểm chụp, ví dụ image_neon:173,214,347,404,595,611 pulse/glow/bar. Không còn animation trong PNG.
4. JS có thực thi, ví dụ image_book ngang:54–57,192–204 sao ngẫu nhiên, nên hai lần chụp có thể khác. Không có callback đồng bộ theo fps.
5. SVG local dùng được như static_sky.svg. SVG động cũng chỉ giữ một trạng thái. Canvas có thể vẽ trước capture, WebGL và hiệu năng chưa thử. Không thấy video encoder từ canvas.
6. Thẻ video nếu phát được trong browser vẫn bị chụp tĩnh. networkidle không xác nhận video decoded hoặc đúng mốc font/animation.
7. Có ghép riêng PNG omit_background + clip bằng FFmpeg S/frame_processor.py:317–425, S/video.py:514–591. Phải giữ alpha ở vùng muốn thấy clip.
8. Có thể làm video toàn màn hình bằng overlay trong và clip cùng tỷ lệ. contain có thể có viền đen. image_full chỉ là ảnh.
9. Có thể thêm HTML đúng convention vào thư mục độ phân giải, xác thực bằng discovery/preview. AssetBased hardcode nên cần sửa selector riêng.
10. Có thể dùng hoàn toàn local, như nền mẫu kiểm chứng. Dùng đường dẫn thực sự resolve được từ HTML tạm, font cục bộ có quyền. Tránh phụ thuộc networkidle cho CDN.
11. Thay tham số khi mẫu khai báo. Không có hệ thống logo toàn cục (§17). Không dùng ext ghi đè title/text/image đã bảo vệ.
12. Duy trì bộ Zayden bằng tên image_zayden, video_zayden theo kích thước, giữ riêng khỏi mẫu upstream. Ngang chưa có sẵn video_*.
13. **PROPOSED** · Thêm capture có clock xác định cho một số component hoặc đưa vào như MP4 có sẵn. Có thể dùng chung Chromium và encoder, cần thêm đường truyền nhiều frame, giới hạn RAM và đồng bộ, chỉ sửa CSS không đủ.

**Bổ sung bố cục theo nhóm** · Dòng tham số ở bảng là mốc đọc DOM, gồm cả chỗ trong head. Tên dưới đây bỏ tiền tố image_ nếu là ảnh. Phân biệt nền CSS và vị trí media.

|Tỷ lệ, mẫu|Vùng chính và nền|Thứ tự chữ đọc trong khung|
|---|---|---|
|Vuông minimal_framed|Khung sáng #fafafa, ảnh contain trong section|Title, ảnh, text ở footer|
|Dọc blur_card, cartoon, default, elegant, fashion_vintage|Lần lượt card trên nền mờ, ảnh nền ngoài và hộp sáng, nền sáng #fafafa, khung trên gradient nhạt, nền hồng #e8d5cc|Title → khung ảnh → lời. Footer theo bảng.|
|Dọc modern, neon, purple|Trang trí accent, bảng phát sáng, gradient tím #302b63. Ảnh ở giữa|Title trang trí, media, lời, nhận diện|
|Dọc life_insights, life_insights_light, psychology_card|Tương phản đen/trắng, giấy sáng #F5F1E8, card tối #0a0a0a|Tiêu đề, vùng minh họa và lời. psychology_card đặt ảnh và lời cùng khối media.|
|Dọc book, excerpt, long_text|Nền tối, thẻ trích dẫn, nền xám. Vùng đọc nổi bật|book có subtitle và ảnh trước lời. excerpt kết hợp ảnh và title, long_text ưu tiên diện tích lời.|
|Dọc full, healing, health_preservation, satirical_cartoon|Ảnh làm nền toàn phần hoặc trang trí, chữ trên lớp tương phản|Title và lời, riêng satirical_cartoon chỉ title. healing có signature và index.|
|Dọc simple_black, simple_line_drawing|Ảnh giữa, nền đen hoặc thẻ trắng trên đen|Một trường chữ phía trên, footer dưới|
|Dọc static_default, static_excerpt|Sky và gradient hoặc thẻ trích dẫn sáng|Title rồi text, footer hoặc chữ ký|
|Dọc asset_default, video_default, video_healing|Ảnh contain hoặc clip dưới overlay, trường hợp video giữ vùng trong|Asset đặt title trên và lời dưới. Hai video dùng title, lời và nhận diện.|
|Ngang book, film, full|Nền tối, dải phim đen, nền ảnh phủ|Các vùng title và lời đọc cùng ảnh, footer bên dưới|
|Ngang ultrawide_minimal, wide_darktech|Nền trắng giữa các vùng nhấn hoặc nền #0a0f1f với ảnh phải|Mẫu đầu kẹp ảnh giữa các khối chữ, mẫu sau chữ trái|

## 10. Motion and Animation Audit — Nguồn chuyển động

**VERIFIED_SOURCE** · Áp dụng cả HEAD cho các đường render không đổi (§4).

|Hiệu ứng|Kích hoạt, UI, kết quả và khả năng tái dùng|
|---|---|
|Chuyển động thật, camera, nhân vật, môi/pose|Clip upload hoặc model ngoài §6–8, gồm I2V, T2V, digital human, action transfer. Có frame thay đổi. Camera theo prompt hoặc nguồn, thiếu track camera điều khiển được.|
|Scale, crop, pad, lớp phủ|S/frame_processor.py:395–425 truyền contain, replace_audio True. S/video.py:514–591 có contain + pad đen, cover + crop, stretch, overlay PNG và libx264. Là hình học cố định, không có điều khiển đường đi UI. Có thể tận dụng cho nền chuyển động, khung ảnh nhỏ tĩnh trên clip. Không có editor PiP hai video, tách nền người hay keying tổng quát.|
|Ảnh tĩnh và cắt cảnh|S/video.py:641–667 loop still, crf23 medium yuv420p. :131–164 copy một clip, :169–205 concat demuxer safe=0 copy, :208–250 nhánh filter. Hard cut, không tự crossfade. :886–996 trim hoặc giữ frame cuối/đen.|
|Ánh sáng/chữ|§9 keyframe CSS chỉ ảnh chụp. S/video.py:677–764 loop nhạc và afade âm thanh. Pha mờ này không đổi pixel. MoviePy ở W/action_transfer.py:122 đọc thời lượng.|
|Chưa thấy đường thực thi ra MP4|Zoom/pan/Ken Burns, xoay động, slide, dissolve, fade hình, motion blur, parallax, easing, interpolation, chữ chạy/highlight từng từ, overlay động tự dựng, audio-reactive, chart/diagram động và timeline keyframe. Không tính nội dung tình cờ có trong clip.|

**PROPOSED** · Rẻ nhất là clip đúng tỷ lệ dưới overlay. Với ảnh, scale oversample rồi zoompan giới hạn khoảng 1→1,05 trong round(duration×fps) frame, tránh rung và cắt chữ. Với chữ dùng ASS theo cue hoặc vài PNG bật theo khoảng thời gian. Với biểu đồ/SVG ưu tiên 2–3 trạng thái hoặc clip local. xfade cần chuẩn hóa timebase, fps và kích thước, phải bù phần overlap hoặc giữ cut để không xê dịch TTS. Chi phí §19.

## 11. Custom Media and Local Asset Audit — Mười quyết định

**VERIFIED_SOURCE** · W/asset_based.py:103–138 uploader nhiều jpg/jpeg/png/gif/webp và mp4/mov/avi/mkv/webm vào temp/assets_UUID. Trùng tên có nguy cơ ghi đè. P/pipelines/asset_based.py:166–300 kiểm tra tồn tại, bỏ qua file thiếu/loại lạ, lưu path, type, name, description vào asset_index. GIF không bảo toàn motion qua PNG. Extension hợp lệ chưa bảo đảm codec. SVG chỉ nên là tài nguyên mẫu tin cậy.

- C1/C2 · S/api_asset_analysis.py:28–35,63–134,141–173 → D/vlm_client.py:28–70 và D/vlm_dashscope.py:21–80 MultiModalConversation.call không stream, qwen3.7-plus/3.6-plus/3.6-flash/3.5-omni-plus theo catalog. Hoặc S/image_analysis.py và S/video_analysis.py:66,118–190 gọi graph, lấy texts/node hoặc txt URL. Fallback mô tả video khi lỗi :274–282 của pipeline không phải chế độ offline. Không có caption từng shot theo timecode.
- B5 · :321–397 ghép yêu cầu, title, mô tả và ID cho LLM suy ra scene_number, asset_path, narrations (1–5), duration dương. Kiểm tra thứ tự và ánh xạ ID, :399–433 matched_asset thống kê tái sử dụng, không ép duy nhất. :434–539 chọn 1080x1920/asset_default.html 30 fps, gán video_path hoặc image_path theo loại. :540–673 TTS từng câu rồi concat. :677–751,945–1014 tùy chọn video API từ ảnh, có thể lấy đuôi cảnh trước thay chính ảnh đã chọn. Tắt khi cần giữ mapping.
- S/frame_processor.py:77–114 tránh sinh khi image_prompt là None, bỏ TTS đã có. :369–375 có thể đưa đường dẫn video vào image của asset_default, script :156–171 có thể tạo img lỗi trên overlay. **UNVERIFIED** về biểu hiện thực tế. Thử video có pattern trước khi xuất bản.

|Câu hỏi|Kết luận từ các đường trên|
|---|---|
|1. Chỉ định từng cảnh?|Không có editor đó, chỉ chọn pool. Python đã có slot path.|
|2. Thư mục?|Multi-upload hoặc truyền list path từ Python, không thấy quét thư viện thư mục tự động.|
|3–4. Bỏ VLM/thương mại?|Custom Media nguyên bản yêu cầu phân tích theo loại trước khi viết. Có thể dùng graph riêng, không bắt buộc vision API thương mại. Không có đường tin cậy bỏ cả hai qua UI.|
|5–7. Tự mô tả, tên file, JSON?|Chưa có input tương ứng. **PROPOSED** · Mô tả thủ công điền asset_index để giữ B5, hoặc sort scene_001 và nhập manifest đi thẳng VideoScript để bỏ cả B5. Không để LLM chọn lại.|
|8. Stock?|Dùng như file có quyền đã lưu, chưa có search/provenance.|
|9. Full-screen?|Bộ ghép có khả năng. Cần cùng tỷ lệ và vùng overlay trong, chưa có tùy chọn bỏ title/footer một cách thống nhất.|
|10. Tutorial?|Nhận clip quay màn hình lẫn ảnh, không bảo đảm thứ tự, vị trí cắt, thời lượng hoặc giữ tiếng demo. Chuẩn bị clip đã cắt sẵn và dùng mapping §23. Không có recorder tích hợp.|

Điều chỉnh thời lượng, âm thanh, tốc độ và tỷ lệ theo §10,16. **PROPOSED** · validate trước TTS, thiếu file báo theo số cảnh, không thay ngầm, cho phép reuse có chủ đích. Cách này hỗ trợ thư viện local, screen recording, Edge và lời Codex mà không cần gửi hình ra ngoài.

## 12. Stock Media Integration Feasibility — Tìm tư liệu

**VERIFIED_DOCUMENTATION** · Đối chiếu ngày 31/12/2026 theo ngày máy làm việc, không gọi API. Giấy phép nội dung, điều kiện tích hợp API và quyền đối với người/nhãn hiệu trong ảnh là ba kiểm tra riêng. Số dưới đây là hạn mức mặc định công bố, kiểm tra header và điều khoản tại thời điểm dùng. Không xem quyền tải là quyền bán lại file.

|Nguồn và bằng chứng chính thức|Truy cập, tìm kiếm và dữ liệu|Sử dụng và giới hạn|Đánh giá tích hợp (ESTIMATED)|
|---|---|---|---|
|[Pexels API](https://www.pexels.com/api/documentation/) · [mức miễn phí](https://help.pexels.com/hc/en-us/articles/47677890260761-Is-the-Pexels-API-free-to-use) · [cache](https://help.pexels.com/hc/en-us/articles/900006470063-What-steps-can-I-take-to-avoid-hitting-the-rate-limit) · [license](https://www.pexels.com/license/)|Authorization header, 200/giờ và 20.000/tháng. /v1/search và /videos/search, query, size, landscape/portrait/square. ID, tác giả, URL nguồn, kích thước, biến thể, duration video. Orientation không đảm bảo chính xác 9:16.|Miễn phí, có thể biên tập vào video thương mại theo giấy phép. License chung không bắt buộc credit, API yêu cầu link nổi bật đến Pexels, nên ghi tác giả và link từng asset. Cache response 24 h được khuyên dùng. Không bán bản nguyên trạng, phân phối lại dạng kho stock hay ám chỉ endorsement.|Thấp–vừa, thử đầu tiên cho cả hai loại, metadata hình học tốt, chủ đề kỹ thuật vẫn cần người duyệt.|
|[Pixabay API](https://pixabay.com/api/docs/) · [license](https://pixabay.com/service/license-summary/)|key trong query nên phải che URL log. Miễn phí mặc định 100/60 s theo key. /api/ và /api/videos/, q, tags, user, kích thước và biến thể video. Ảnh horizontal/vertical, video kiểm tra width/height thực.|Cache request 24 h bắt buộc, hiển thị nguồn khi tìm, tránh nhiều truy vấn tự động và cấm tải hàng loạt có hệ thống. Ảnh chỉ hotlink tạm khi tìm, lưu bản chọn theo hướng dẫn. Giấy phép cho phép biên tập, không cần ghi công chung, cấm phân phối standalone, hạn chế thương mại với nhãn hiệu.|Vừa, thích hợp tra cứu do người dùng khởi tạo, không chạy crawler batch.|
|[Unsplash API](https://unsplash.com/documentation) · [guidelines](https://help.unsplash.com/en/articles/2511245-unsplash-api-guidelines) · [license](https://unsplash.com/license)|Client-ID access key, demo 50/giờ, production theo phê duyệt, không giả định hạn mức. /search/photos, landscape/portrait/squarish, description/alt, author, links, kích thước. Không thấy API clip tương ứng.|Ảnh thuộc license miễn phí cho phép thương mại, không bán bản chưa sửa đáng kể hay tạo dịch vụ cạnh tranh. API bắt buộc hotlink photo.urls, credit Unsplash và tác giả kèm link UTM, gọi download_location khi chọn dùng. Chưa xác minh mô hình cache offline/render tự động phù hợp.|Cao so với nhu cầu. Không đưa vào cache binary chung khi chưa giải quyết điều kiện.|
|[Wikimedia Commons](https://commons.wikimedia.org/wiki/Commons:Reusing_content_outside_Wikimedia) và thư viện riêng|Hữu ích cho hình khoa học, SVG, lịch sử, clip. Ưu tiên tuyển thủ công, xem file page, tác giả, nguồn, license từng file. Hạn mức và chính sách API Commons chưa thẩm định.|Kiểm tra ghi công, thay đổi, ShareAlike nếu áp dụng. Với file tự quay vẫn kiểm tra quyền với màn hình, phông, logo và người thật. Không cần API cho kho local.|Nhập local đơn giản nhất, kiểm tra quyền có thể tốn thời gian.|

**PROPOSED** · §3,11 không có module tương đương. Tách tìm kiếm khỏi tạo ảnh. Ở W/asset_based.py:475–593 sau khi có script, cho người dựng yêu cầu 1 query cụ thể bằng tiếng Anh, fallback 1 query rộng hơn nếu thiếu. Gộp query giống nhau theo provider, locale, orientation, trang. Tối đa vài kết quả preview, không tải tất cả. Dùng thứ tự gốc làm prior, không coi là điểm đúng ngữ nghĩa. Lọc quyền, tỉ lệ crop khả dụng, kích thước sau crop, thời lượng ≥ audio khi biết, loại codec. So từ khóa chủ thể + hành động với title/tags/alt, trừ điểm mất chủ thể khi crop, lặp tác giả, ID hoặc shot gần nhau. Loại trùng bằng ID rồi SHA-256 file, nếu cần so thumbnail gần giống sau khi được phép tải. Không ghép footage chung chung cho tuyên bố cụ thể. Điểm thấp → giữ chỗ cho sơ đồ local hoặc yêu cầu chọn lại.

Chỉ lấy file đã duyệt, lưu provider, id, author, page URL, license URL, ngày lấy, điều kiện ghi công, query, hash và cảnh dùng, không lưu signed URL lâu dài. Tách cache metadata có TTL khỏi file project có quyền lưu. Khóa lựa chọn trước khi chạy AssetBasedPipeline, hỗ trợ thay riêng một cảnh mà giữ narration. Không cần LLM theo cảnh. Không tự chuyển sang API sinh khi 429, rỗng hay cấm cache.

## 13. Agent-Powered Visual Generation — Giới hạn từng CLI

**VERIFIED_LOCAL_CAPABILITY** · codex exec --help có -i/--image, --output-schema, --ephemeral. codex features list báo image_generation và view_image stable true, image_generation_animation under development false. agy --help có --input-format, --output-format, --json-schema, -p, không thấy cờ riêng cho video. copilot --help có --attachment cho ảnh/audio/document, --output-format và cấu hình MCP. Đối chiếu phiên bản trong AGENT_PROVIDER_AUDIT.md và S/llm_providers/codex.py:12. Chỉ kiểm tra help/features, không thử quyền server.

**VERIFIED_DOCUMENTATION** · Căn cứ ngày 31/12/2026. [OpenAI Image generation, mục Codex CLI](https://learn.chatgpt.com/docs/image-generation), [Codex CLI](https://learn.chatgpt.com/docs/codex/cli), [MCP](https://developers.openai.com/codex/mcp/), [Google CLI features](https://antigravity.google/docs/features/?tab=cli), [headless](https://antigravity.google/docs/cli/headless/), [tên công cụ trong hooks](https://antigravity.google/docs/hooks/?tab=cli), [GitHub CLI](https://docs.github.com/en/copilot/how-tos/copilot-cli/use-copilot-cli/overview), [GitHub image generation](https://docs.github.com/en/copilot/concepts/agent-capabilities/agent-powered-workflows-and-operations/image-generation). B–E là **ESTIMATED** về khả năng viết mã dưới dạng text, không phải kiểm chứng render. Dấu ? = **UNVERIFIED** ở đúng phiên bản, model hoặc quyền.

|Khả năng|Codex 0.180.0|Antigravity 1.6.6|Copilot 1.0.129|
|---|---|---|---|
|A. Mô tả, prompt|Text qua exec, đã tích hợp|Text qua agy -p|Text qua copilot -p|
|B. SVG|Chuỗi XML|Chuỗi XML|Chuỗi XML|
|C. HTML/CSS|Mã layout|Mã layout|Mã layout|
|D. Animation JS|Mã, cần runtime|Tương tự|Tương tự|
|E. Canvas/WebGL|Có thể mô tả logic, hiệu năng ?|Tương tự|Tương tự|
|F. Spec JSON|Schema file và validate ứng dụng|--json-schema cho kết quả cuối|JSON envelope không đảm bảo schema miền, validate riêng|
|G. Hiểu ảnh|CLI hỗ trợ input, runner Pixelle cấm|ImagePaths của tool sửa ảnh chưa chứng minh VLM headless ?|Attachment cần model nhận ảnh|
|H. Hiểu video trực tiếp|?|?|?, audio không chứng minh video|
|I. Ảnh raster thực|Tài liệu CLI tương tác nêu $imagegen và ảnh tham chiếu. Feature có trên máy. Quyền, quota, file trả về qua exec cách ly ?|Google ghi generate_image(Prompt, ImageName, ImagePaths) trong danh sách hook. Khả dụng ở agy -p, gói và chi phí thực ?|GitHub nêu rõ CLI, công cụ dùng GPT Image 2.5 Flare, tính AI credits riêng, loại Free/Student, phụ thuộc policy. Phiên bản cài, tài khoản và chế độ -p ?|
|J. Sinh video native|Chưa xác minh, flag animation tắt không chứng minh T2V|Chưa xác minh|Chưa xác minh|
|K. Tool ngoài|Có cơ chế MCP, bị giới hạn tại Pixelle|MCP theo tài liệu CLI|MCP qua CLI. Cả ba cần tool/server và quyền riêng theo dịch vụ|

**VERIFIED_SOURCE** · S/llm_providers/codex.py:12–29,46–101,102–158 chỉ text/json, kiểm tra phiên bản, cwd tạm, read-only, ephemeral, không user config/search/subagents, tắt shell, view_image, plugins, image_generation, hooks và các công cụ khác. S/llm_providers/cli_runner.py:13–104 và windows_job.py:67–86 quản lý process. Không có hợp đồng nhận binary. Không coi subscription là khóa REST hay bảo đảm miễn phí. **PROPOSED** · Tạo ảnh thủ công riêng trong sản phẩm được cấp quyền rồi nhập file nếu có nhu cầu. Tự động hóa chỉ sau khi có hợp đồng headless chính thức, adapter media tách biệt, opt-in chi phí, vùng ghi riêng, kiểm tra path, format, số lượng và quota. Giữ nguyên runner text. Không dùng token riêng tư hoặc giao diện web tự động.

## 14. Procedural Visual Generation — Đồ họa có giới hạn

**PROPOSED / ESTIMATED** · So sánh với một screenshot mỗi cảnh (§9). Mức RAM giả định xử lý tuần tự. Chi phí thấp không tính thời gian thiết kế ban đầu.

|Cách|Chất lượng và độ nhất quán|Token, CPU/RAM, thời gian|Công triển khai/bảo trì, an toàn và phục hồi|
|---|---|---|---|
|SVG độc lập do Agent viết|Vector sắc, có thể sai hình học/nhãn|Nhiều XML, một raster, thấp|Vừa–cao. Phải lọc script, foreignObject, URL, event, độ sâu và kích thước. Review, raster tĩnh hoặc thay PNG.|
|Spec + renderer tin cậy|Cao với sơ đồ, đồng nhất|Ít token, 1 screenshot, thấp|Vừa lần đầu, thấp về sau. Schema enum, số hữu hạn, nhãn ngắn. Lỗi → card có kiểm duyệt.|
|HTML do Agent viết|Trần cao, dàn trang biến động|Nhiều token, tài nguyên khó đoán|Cao, chỉ xem như bản thiết kế cần review, không chạy tự động.|
|HTML/CSS đã duyệt|Nhận diện tốt, tái dùng nhiều|Ít token, một ảnh rẻ, chuyển động cần capture|Thấp cho still. Kiểm tra overflow, font, chụp trạng thái cuối nếu lỗi.|
|Chromium từng frame, SVG/Canvas|Cao cho trục thời gian, đồ thị, toán|Tới 30 ảnh/s, CPU cao, RAM cao nếu buffer|Cao. Seek t=i/fps, đợi font và render-ready, stream sang encoder, retry clip riêng.|
|FFmpeg zoompan/overlay/ASS|Tốt cho nhấn vùng, hạn chế với đồ họa phức tạp|Không cần token, CPU vừa, RAM hữu hạn|Nhỏ–vừa. Preset filter cố định, duration theo audio, fallback still có báo.|
|Clip animation dựng trước|Trần cao và nhất quán, ít tùy biến|Không token, decode + encode, cần đĩa|Nhỏ trong Pixelle, quản lý license, đầu cuối clip và phiên bản.|
|Hai trạng thái trước/sau, screenshot thật|Rất tốt cho tutorial và debug|Không hoặc ít token, 1–2 ảnh|Thấp. Giữ vùng UI cố định, crop có chủ đích, kiểm tra diff và che dữ liệu.|

Ưu tiên ba component tĩnh có thể nâng cấp từng phần. Flow dùng node/edge cho mạng, pipeline, sơ đồ khoa học. Compare dùng hai cột cho diff code, terminal giả lập có nhãn, UI mockup hoặc kết quả trước/sau. Series dùng nhãn, đơn vị và số liệu do người biên tập cung cấp cho bar chart, timeline và infographic. Dùng DOM textContent, SVG template cố định, CSS token màu và font local. Không cho Agent bịa số đo, chạy terminal hoặc cấp shader. Nếu cần động, pre-render thành clip local và dùng video_path, không cần engine mới.

## 15. Storyboard Intelligence — Một lần lập kế hoạch

**VERIFIED_SOURCE** · P/utils/content_generators.py:48–172,230–288, P/pipelines/standard.py:107–276 tạo narration, title và prompt ở các bước riêng. B1 hiện là danh sách lời, B5 dựa trên mô tả có sẵn (§11). S/llm_providers/codex.py:102–158 đã hỗ trợ JSON Schema nhưng consumer B1 chưa đọc object cảnh mở rộng. Không thể chỉ sửa prompt.

**PROPOSED** · Giữ B1 cũ làm mặc định. Một lựa chọn mới trả scenes với scene_number, narrations (tái dùng cấu trúc B5), visual_intent, kind thuộc local/stock/flow/compare, queries 0–2 và label ngắn. Ví dụ rút gọn, chưa sinh bằng Agent.

~~~json
{"scenes":[{"scene_number":1,"narrations":["That shortcut your phone suggested this morning? AI probably helped you dodge a traffic jam"],"visual_intent":"Two routes around a blockage","kind":"flow","queries":[],"label":"A faster route"}]}
~~~

Agent lo quan hệ lời–hình, danh từ tìm kiếm, ý nối với cảnh trước. Có thể thêm ref đến cảnh đã có nếu thực sự cần cùng chủ thể. Python kiểm tra N, thứ tự, text, độ dài, query theo kind, quyền nguồn, chọn file, ratio, bố cục, vùng an toàn, fallback được chấp nhận, duration từ TTS. Title nhập trước hoặc trả cùng lần. Camera, transition, highlight theo preset, không yêu cầu cả hai prompt ảnh/video, thời lượng dự đoán hoặc đường dẫn do model chọn. Chỉ bổ sung prompt khi chọn backend sinh. Planner không được phép tự mở dịch vụ. Với 10 cảnh thử một lượt, không cam kết chất lượng đến 80 cảnh mà chưa test.

**Chi tiết triển khai quan trọng** · S/llm_service.py:63–96 có hai kiểu kiểm tra khác nhau. Với VisualPlan lồng object, truyền response_type=VisualPlan để dùng model_validate(strict=True), đặt giới hạn và kiểm tra liên trường trong model. Đường json_schema thuần hiện kiểm list[str] theo minItems, sẽ từ chối mảng scene object. Kiểm thử schema thật của adapter bằng fixture trước khi thử quota. Dùng operation riêng để đếm và giữ nguyên B1.

## 16. Audio, Subtitle and Timeline Analysis — Đo khoảng lặng

**VERIFIED_SOURCE** · S/frame_processor.py:77–114,151–193,197–275,447–462 tạo TTS trước media và probe thời lượng. Ảnh theo audio. Với video sinh, kết quả hoặc probe có thể ghi lại frame.duration, không nên dùng riêng giá trị này để căn phụ đề. AssetBased :482–487 mặc định zh-CN-YunjianNeural 1.2 nếu thiếu cấu hình, cần truyền en-US-GuyNeural 1.0. :585–673 nối MP3, probe lại, :690 làm tròn lên cho video API. :815 đo tổng cuối. S/video.py:300–310,358–504,886–996 so lại hai stream, video ngắn giữ đuôi bằng tpad clone hoặc đen theo chiến lược, dài quá tolerance 0,3 s thì trim, có nhánh apad. Stream copy có sai số keyframe. Không time-stretch lời, không loop footage theo mặc định. replace_audio loại tiếng nguồn, tùy chọn khác có thể mix. Chỉ BGM loop/fade (§10). Không có gap lịch chung hay overlap transition.

**VERIFIED_ARTIFACT** · V/storyboard.json:25–150, thứ tự 1→10. Thời lượng giây [6.624, 5.568, 5.904, 4.488, 6.432, 5.160, 6.528, 4.680, 5.808, 4.920]. Giải mã từng MP3 mono 24 kHz, cửa sổ RMS 10 ms vượt −40 dBFS cho khoảng lặng đầu [210,210,210,230,210,210,210,170,220,200] ms và cuối [860,890,920,880,900,890,890,870,900,910] ms. FFmpeg silencedetect=n=-40dB:d=0.6 trên final.mp4 đo 9 điểm nối lần lượt 1,065 / 1,101 / 1,117 / 1,093 / 1,097 / 1,085 / 1,060 / 1,071 / 1,107 s. Khoảng 9,8 s tổng. Ba khoảng nội câu 0,917 / 0,934 / 0,969 s kết thúc gần 3,493 / 25,145 / 36,933 s tương ứng câu hỏi. Đuôi cuối 0,910 s. Phần lớn khoảng nghỉ nối đã có trong audio trước encode. Chưa tách tác động của dấu hỏi toàn chiều rộng khỏi ngữ điệu tự nhiên. Ngưỡng âm lượng không phải ranh giới âm vị.

P/utils/tts_util.py:154–180 chỉ nối chunk audio, :181 trở đi retry mạng có giới hạn, dừng 401/403/429. .venv/Lib/site-packages/edge_tts/communicate.py:108,184–198,223–231,448–449 hỗ trợ WordBoundary và SentenceBoundary, mặc định câu. Không giữ timestamp trong app, không thấy export SRT/VTT hoặc karaoke. Chữ §9 được burn-in theo cảnh nếu có text. Không có safe zone toàn hệ thống.

**PROPOSED** · Chuẩn hóa tiếng Anh trước cả TTS và render, giữ contraction, số thập phân và viết tắt. Đo đầu/đuôi riêng, giữ biên cho phụ âm, thử gap tổng 250–400 ms, không cắt im lặng nội câu. Nghe A/B, probe lại trước chọn clip. Bật WordBoundary khi cần, lưu offset/duration trên audio, trừ phần cắt, cộng độ dài segment thực đã nối, ép cue tăng dần. Xuất SRT/VTT tùy chọn hoặc ASS highlight sau khi test lệch. Wrap theo chiều rộng font thực, tối đa hai dòng/cue, preset vùng an toàn theo tỷ lệ. Chưa có bằng chứng cần VoiceSync. Chỉ đánh giá sau nếu alignment giọng thu ngoài hoặc drift còn rõ, không truy cập dự án khác.

## 17. Branding and Licensing — Tách bốn lớp

- **VERIFIED_SOURCE** · web/app.py:33, web/pages/1_🎬_Home.py:39, web/pages/2_📚_History.py:38, web/i18n/locales/{en_US,zh_CN}.json:5,106 là title, subtitle và preview UI. Không thấy bước ghép logo ứng dụng bắt buộc vào master trong S/video.py:108–250,514–764.
- **VERIFIED_SOURCE** · Từng vùng chữ ở bảng §9. Ví dụ static_default:238,254–274 dùng nền, title, text, author @Pixelle.AI, describe và brand Pixelle-Video. signature là slot khác. Đổi tham số mẫu qua C/style_config.py:517–610, kiểm tra preview với văn bản thật. Đọc riêng link ảnh image_cartoon:20, Google Fonts ở các mẫu §9 và hình/trang trí nhúng. Không suy ra quyền dùng thương mại từ URL. W/api_workflows.py:242–245 watermark backend là tùy chọn độc lập, kiểm tra đầu ra và quyền nhà cung cấp trước khi dùng.
- **VERIFIED_ARTIFACT** · ffprobe V/final.mp4 encoder Lavf63.16.100, không thấy tag Pixelle trong metadata được kiểm tra. Chữ nhận diện mẫu đã nằm trong pixel, thay metadata không xóa chữ.
- **VERIFIED_SOURCE / VERIFIED_DOCUMENTATION** · LICENSE:1–4,89–119,138–142 và [Apache 2.0 §§4,6](https://www.apache.org/licenses/LICENSE-2.0) quy định khi phân phối phần mềm/bản sửa cần kèm license, đánh dấu file sửa, giữ thông báo liên quan và xử lý NOTICE, không cấp quyền nhãn hiệu chung. NOTICE:1–5,18,36,126 ghi AIDC-AI và thành phần MIT-CMU, BSD, Apache, MIT. Không thấy điều khoản buộc in footer Pixelle trên mọi video. Không suy rộng điều này thành quyền đối với stock, nhạc, ảnh, giọng, font hoặc logo bên thứ ba. Chưa xác minh riêng từng tài nguyên.
- **PROPOSED** · Dùng bộ template Zayden dọc/ngang riêng, channel, logo đã duyệt, watermark nhẹ tùy chọn, font có quyền, CSS variables màu/chữ và cùng quy tắc wrap. Đặt link credit trong mô tả khi cần và giữ thông báo phần mềm. Không cần đổi tên ứng dụng.

**VERIFIED_SOURCE** · Một số chữ không thuộc tham số. templates/1080x1920/static_default.html:275 in “Text-Only Template”, image_neon.html:866,872–874,919,930–931 có slogan và nhãn tiếng Trung. templates/1920x1080/image_ultrawide_minimal.html:178 có SIMPLE, image_wide_darktech.html:279 có PROTOTYPE. Muốn bỏ hẳn phải thay mẫu. Tên trong thẻ title của trang không nhất thiết xuất hiện trong pixel.

## 18. Security and Reliability — Rủi ro trước khi mở rộng

**VERIFIED_SOURCE → PROPOSED** · Đây là nhận xét phòng ngừa từ luồng dữ liệu, chưa kiểm thử khai thác.

|Biên và bằng chứng|Kiểm soát tương xứng|
|---|---|
|S/frame_html.py:291–310,313–383,385–474 escape HTML nhưng script, CSS, URL và file URI có ngữ cảnh khác, Chromium --no-sandbox|Chỉ template do maintainer duyệt, chặn network mặc định cho bộ local, giới hạn thư mục, không tải HTML/SVG thực thi từ Agent. Dùng dữ liệu có kiểu, textContent, không eval. Kiểm tra sandbox browser khả dụng, tách context, timeout và đóng page.|
|W/asset_based.py:103–138 và P/pipelines/asset_based.py:585–673,785–792 dùng tên tệp, danh sách concat và title làm tên output|Map ID → file staging UUID, resolve dưới root kể cả symlink, từ chối UNC, path tuyệt đối, traversal và tên Windows đặc biệt ở manifest. Không nhận raw path REST. Tách title khỏi filename.|
|S/frame_processor.py:464–494, D/image_processor.py:140–215 có nhánh verify=False ở :190|Giữ TLS verification, giới hạn host HTTPS của provider, kiểm tra DNS/IP từng redirect, từ chối private/link-local cho download ngoài, tách địa chỉ server nội bộ người dùng đã cấu hình. Timeout, byte cap, stream file tạm rồi rename.|
|S/video.py:169–205 safe=0, :514–667 và concat AssetBased|Dùng argv, không shell, tên nội bộ không xuống dòng/quote, không chấp nhận filter, protocol hoặc playlist từ manifest. Kiểm tra ffprobe và decode, pixel, fps, duration, dung lượng, ổ đĩa, giới hạn process, dọn riêng temp của job khi lỗi/hủy.|
|S/media.py:257 log params, D/video_client.py:146–163, P/pipelines/asset_based.py:350–386 gửi mô tả cho model|Ẩn prompt/path riêng, key, query và URL ký, không log base64. Metadata chỉ dữ liệu giới hạn độ dài, không được ra lệnh. Validate ID và quyền nguồn bên Python.|
|S/api_media.py:511–665, W/asset_based.py:475–593, api/tasks/manager.py:105–150,209–235|Chế độ local khóa cả phân tích, I2V, fallback và submit mới. Lập dự toán hiển thị trước khi dùng dịch vụ. Không retry POST thiếu idempotency. Khi hủy, dừng tải/encode, báo rõ job ngoài chưa xác nhận hủy. Giữ nguyên giới hạn Codex §13.|

## 19. Hardware and Performance Analysis — Ngân sách máy

**VERIFIED_ARTIFACT** · V/metadata.json:3–4 chênh 105,687 s giữa created_at và completed_at. Không tính đây là benchmark encode hoặc thời gian Agent. 56,203 s thành phẩm tương đương khoảng 1,88 giây tường/giây phim trong cửa sổ đó. Tổng duration mười cảnh 56,112 s, sai khác container khoảng 91 ms. Không có telemetry đỉnh RAM, CPU, VRAM, cache hay tốc độ mạng. **VERIFIED_LOCAL_CAPABILITY** · ffmpeg -hide_banner -filters liệt kê zoompan, xfade, overlay và subtitles/libass. S/video.py:514–667 đang dùng libx264. Không cần giả định có NVENC hoặc Quick Sync.

**ESTIMATED** · Mô hình lập kế hoạch ở 30 fps, 1080×1920 hoặc đảo chiều. N là số cảnh, T là giây. Không cộng trùng chi phí đã nằm trong baseline. Tường thực ≈ setup + sum(TTS + lấy tài sản + capture + encode đoạn) + concat/BGM + duyệt. Nếu song song lấy đường găng. Hai phép ngoại suy thô 105,687×N/10 và 105,687×T/56,203 chỉ minh họa độ nhạy, không phải khoảng tin cậy. Không ngoại suy tốc độ diffusion.

|Đại lượng và giả định|60 s, 10|300 s, 40|600 s, 80|
|---|---:|---:|---:|
|Screenshot cảnh / frame động 30T|10 / 1.800|40 / 9.000|80 / 18.000|
|Tĩnh theo N / theo T, phút|1,76 / 1,88|7,05 / 9,40|14,09 / 18,80|
|Tệp task tĩnh 13,65 MB × N/10|13,65 MB|54,6 MB|109,2 MB|
|Ảnh chọn 2 MB × N, không tính preview|20 MB|80 MB|160 MB|
|Clip đầu vào 8 Mb/s × 1,5T / 8|90 MB|450 MB|900 MB|
|Master giả định 8 Mb/s × T / 8, chưa cộng audio|60 MB|300 MB|600 MB|
|Toàn bộ RGBA thô 8,2944 MB/frame|14,93 GB|74,65 GB|149,30 GB|
|Nếu capture thực được 5 frame/s, riêng capture|6 phút|30 phút|60 phút|
|Tìm stock nếu mọi cảnh cần 1–2 query chưa cache|10–20|40–80|80–160|
|Số lượt planner nếu chia tối đa 10 cảnh/lượt|1|4|8|
|Spec thêm giả định 40–90 token/cảnh|400–900|1.600–3.600|3.200–7.200|

Kiểm tra lại tổng bằng các số §16 trước khi dùng làm chuẩn. Clip chuyển động nén khác hoàn toàn hình tĩnh, phải tính thêm segment, overlay tạm và nguồn chưa cắt. 8 frame RGBA đệm ≈ 66 MB chưa tính browser và bộ nhớ codec, nên stream, một encoder và một browser tại một thời điểm. Giả sử encode được r fps, thời gian mỗi lượt ≈ 30T/r. Với r=15, riêng một lượt là 2/10/20 phút, hai lượt gấp đôi. Đây là bài toán giả định cho lập lịch, r chưa đo.

|Phương án|CPU / RAM tương đối trên máy 16 GB|GPU, tải và rủi ro gián đoạn|Khả năng lặp hàng ngày|
|---|---|---|---|
|Static / SVG tĩnh|Thấp khi chụp, cao khi encode, RAM vừa|Không cần GPU rời. Mạng Agent/Edge nếu dùng. Font, XML và overflow|Tốt nếu asset sẵn|
|Ảnh stock có motion / filter FFmpeg|CPU cao liên tục, RAM vừa, oversample tăng theo bình phương tỷ lệ|Không cần GPU, tải ảnh hoặc local. Rủi ro crop/rung|Tốt nếu preset đơn giản|
|Clip stock / clip tự quay|Decode, scale, overlay rồi merge có thể encode nhiều lần, RAM vừa|Không cần GPU rời. Stock tốn tải, clip local không cần mạng media. Lỗi codec, VFR, ổ đĩa|Tốt nếu chuẩn hóa trước|
|HTML animation / Canvas|Browser + encoder cao, RAM cao nếu tích frame|Không dựa vào GPU. Rủi ro timing, GC, rớt capture|Chỉ dùng cho insert ngắn|
|ComfyUI CPU|Rất cao, có thể vượt RAM §8|Tùy model và node, chưa biết thời gian và khả năng chạy CPU|Không lập cam kết sản lượng|
|API ảnh / video|CPU chủ yếu hậu kỳ, RAM vừa|GPU từ xa. N job hoặc 2N nếu qua ảnh đầu, polling và tải, quota, kiểm duyệt, retry|Phụ thuộc dịch vụ, video nhiều điểm chờ hơn|

Ước lượng lượt text Standard = I(generate) + I(thiếu title) + I(batch prompt media) trước retry và tác vụ phụ §7. Fixed + title + local = 0. Asset cũ ≈ N phân tích cho N file + một B5, phân tích không phải N lượt Codex. Planner mới ≈ ceil(N/b), b là số cảnh mỗi batch. Mẫu 9.035 input không phải hằng số. Tổng input ≈ tổng overhead theo phiên + prompt, ngữ cảnh và dữ liệu batch. Output ≈ narration + N×spec. 40/80 cảnh cần chia theo chương vì giới hạn UI/REST §6. Nếu xác suất lỗi độc lập p mỗi request, rủi ro ≥1 lỗi trong k lượt là 1−(1−p)^k, p chưa đo. Năng suất = floor(phút khả dụng / (phút chuẩn bị + dựng + duyệt + sửa)). Ví dụ giả định 4 giờ và 45 phút/video cho phép 5 video, không phải số lượng đã chứng minh.

## 20. Comparative Decision Matrix — Chọn cách sản xuất

**ESTIMATED** · 1 bất lợi nhất, 5 thuận lợi nhất, điểm = tổng điểm × trọng số /100. Chi phí là tiền phát sinh, công lao động phản ánh ở tự động và công triển khai. Xét Zayden có thể tự ghi demo và chuẩn bị hình, chưa có workstation diffusion. Mọi điểm là phán đoán, đặc biệt B, I và phí dịch vụ. Không đồng nhất với số liệu chất lượng đo được.

|Cách|Đúng ý 20|Trần hình 15|Ít tiền 15|Tự động 15|Máy 10|Ít công 10|Dễ giữ 5|Ít token 5|Ổn định 5|/5|
|---|---|---|---|---|---|---|---|---|---|---|
|A|4|5|2|5|5|4|3|3|3|3.95|
|B|3|4|5|2|1|1|3|2|2|2.80|
|C|3|4|5|4|4|3|4|4|4|3.85|
|D|4|4|5|4|4|3|4|4|3|4.00|
|E|5|5|5|2|5|3|5|5|5|4.35|
|F|4|3|5|3|4|2|2|3|2|3.40|
|G|4|4|5|3|3|2|4|3|4|3.65|
|H|4|4|5|4|5|3|4|5|4|4.20|
|I|4|4|3|2|5|2|3|3|3|3.30|
|J|5|5|5|3|4|2|4|4|3|4.10|
|K|3|4|3|4|4|5|3|3|3|3.60|

Cơ sở cho từng hàng, theo thứ tự các nhóm tiêu chí ở trên.

- A · API sinh gốc có thể minh họa đẹp, UI kỹ thuật dễ sai. Trả phí đổi lấy tự động cao, server gánh tải, adapter đã có nhưng model đổi và prompt, retry, quota làm giảm độ ổn định.
- B · ComfyUI local tùy biến tốt nhưng tùy checkpoint. Tiền API thấp, tự động thực tế bị giới hạn bởi RAM và cài node, cần quản trị graph, prompt chi tiết, rủi ro thiếu bộ nhớ. Điểm token thận trọng cho nhiều vòng tinh chỉnh, bản thân diffusion không dùng token Agent.
- C · Stock ảnh thường chung, hình nét, rẻ, dễ tìm tự động. Máy đủ zoom, cần search và filter, preset dễ giữ, query ngắn và ít lỗi giải mã.
- D · Clip có hành động giúp đúng ý hơn C. Cùng nguồn, chi phí và effort tương tự, thêm rủi ro codec/độ dài.
- E · File do người dựng chọn đúng demo, trần cao nếu tự quay tốt, không phí API. Mất công biên tập, máy đủ, cần mapping, sau đó ít phụ thuộc, không cần prompt media, chạy lại ổn định.
- F · SVG tùy cảnh nhưng khó nhất quán, rẻ, bán tự động, máy đủ. Tốn validator, review, XML dài và dễ vỡ bố cục.
- G · HTML động thể hiện tốt, không phí, cần template và clock. Capture CPU nặng, công ban đầu cao, preset tái dùng, mức token tùy cách viết template, chạy ổn khi kiểm soát thời gian.
- H · Spec + component nhất quán cho sơ đồ, thiếu cảnh quay thực. Rẻ, dễ batch và chạy CPU. Cần thư viện nhỏ, spec ngắn, validator và fallback dễ kiểm thử.
- I · Ảnh native có tiềm năng, giá trị quota chưa biết, headless chưa kiểm chứng. Nhẹ máy, khó tích hợp cách ly an toàn, phụ thuộc CLI, prompt và quyền dịch vụ.
- J · Kết hợp có trần cao nếu kiểm duyệt, không bắt buộc trả phí. Nhiều nhánh làm giảm tự động, tăng công và điểm lỗi dù máy đủ và spec ngắn.
- K · Custom Media nguyên trạng tiện, chọn pool tốt nhưng model có thể ghép sai, tốn VLM hoặc server. Ít sửa, phụ thuộc nhiều nguồn, thêm mô tả và lỗi matching.

**Quyết định** · Chọn E cho lần tới. Nếu thiếu tư liệu khiến cả đúng ý và chất lượng E giảm 1, còn 4,00, H vượt lên. Chỉ bổ sung H hoặc D sau khi nhận ra loại cảnh thiếu thường xuyên. Không bắt buộc xây cả J.

## 21. Existing Video Case Study — How Artificial Intelligence Is Changing Our World

**VERIFIED_ARTIFACT** · Tóm ý tiếng Việt đúng thứ tự V/storyboard.json. **PROPOSED** · Toàn bộ cột hình sau là kế hoạch, chưa dựng. Các từ trong ngoặc kép sau nguồn là query tùy chọn. Agent chỉ đề xuất nội dung có cấu trúc, renderer và biên tập viên kiểm soát hình. Dùng một màu cho gợi ý, màu khác cho bước kiểm chứng.

|Cảnh, dòng, giây, ý|Hình chính, loại, nguồn hoặc query|Agent → cách vẽ local dự phòng|Chuyển động, bố cục, chữ và điểm cắt|
|---|---|---|---|
|1 · 25 · 6,624 · Điện thoại tránh tắc đường|Clip tự dựng bản đồ giả lập, hoặc “aerial highway traffic”|Hai tuyến, nút tắc → SVG đường gấp khúc và đường vòng|Tô đường tắt trên bản đồ tràn, “A faster route?”, cắt theo đường sang 2|
|2 · 38 · 5,568 · Nhận mẫu giao thông|Giữ bản đồ, thêm minh họa dòng xe, “city traffic timelapse”|Gợi ý pattern → các chấm theo làn, không số liệu giả|Đổi mật độ, chia trước/sau, “Patterns in motion”, cắt cùng vùng sáng|
|3 · 51 · 5,904 · Đánh dấu thay đổi để bác sĩ xem|Clip có quyền “radiologist reviewing scan”, không dữ liệu bệnh nhân|Nhãn review → hai lưới trừu tượng khác một ô, ghi illustrative|Zoom nhẹ vùng đánh dấu, bác sĩ ở khung chính, “Flag for review”, cắt theo khung chữ nhật|
|4 · 64 · 4,488 · Mô tả ảnh cho người khiếm thị|Quay màn hình ảnh tự chụp với mô tả đã xác minh|Đề xuất alt text đã duyệt → thẻ ảnh và mô tả|Hiện caption dưới ảnh, “Describe this photo”, cắt sang thẻ câu hỏi|
|5 · 77 · 6,432 · Học toán qua thể thao|Ảnh bóng rổ tự quay, “basketball free throw”|Ví dụ phân số → 3 trong 5 chấm sáng|Từng chấm theo nhịp, bố cục bảng điểm, “3 out of 5”, cut sang danh sách|
|6 · 90 · 5,160 · Rút gọn họp|Quay demo văn bản hư cấu trong editor local|Nhóm ý → đoạn dài và hai bullet|Thu nhỏ khối trái, hiện phải, “Meeting → summary”, giữ viewport sang 7|
|7 · 103 · 6,528 · Có thật mọi người đồng ý?|Dùng lại tài liệu 6, thêm ý kiến bảo lưu có thật trong ví dụ|So mệnh đề → highlight “proposed” và “approved”|Kéo focus giữa hai câu, “Agreed by whom?”, cắt vào dấu hỏi|
|8 · 116 · 4,680 · Tự tin mà sai|Bảng đối chiếu local với phép tính kiểm được|Cặp claim/check → trình bày ví dụ cố ý sai kèm sửa ngay|Đóng dấu sai và hiện đúng, “Check the facts”, hard cut|
|9 · 129 · 5,808 · Hệ quả khi lọc hồ sơ|Sơ đồ hồ sơ giả, hoặc “reviewing applications desk”|Flow sàng lọc → thẻ ẩn danh và điểm kiểm tra người thật|Di chuyển một thẻ sang review, “Who gets screened out?”, nối sang checklist|
|10 · 142 · 4,920 · Thử việc nhỏ rồi kiểm tra|Quay thao tác tick trong demo 6–7|Ba bước → checklist tĩnh nếu thiếu clip|Tick tuần tự, canh giữa vùng an toàn, “Try · Check · Decide”, giữ ngắn rồi kết ở âm cuối|

- **Không thêm phí media** · Dùng ảnh tự chụp, quay cục bộ, sơ đồ tự thiết kế cho 1–3, 5, 8–10. Chỉ dùng stock khi quyền rõ.
- **Ít công nhất** · 10 ảnh đã duyệt đánh số, mẫu static theo index §23, cut thẳng, một chủ thể lớn mỗi khung. Giữ lời, sửa dấu.
- **Trần chất lượng thực tế** · Dùng clip thật cho 1, 3–7, 10, trạng thái trước/sau cho 2, 8, 9. Tái dùng vật thể 1→2, 6→7→10 để chuyển ý. Duyệt phát âm, bằng chứng và legibility trên điện thoại. Không cố nhồi hiệu ứng vào cả 10 cảnh.

## 22. Recommended Architecture — Điểm tích hợp

**PROPOSED** · Nhánh nhập có thứ tự đặt ở AssetBasedPipeline, không thêm loại LLM. Dùng một instance cho mỗi job vì self.asset_index và callback là state trên instance (P/pipelines/asset_based.py:78–89,120–150,203). Lưu lựa chọn đã duyệt, không tái lập mapping khi rerun Streamlit.

~~~mermaid
flowchart TD
 A[Lời đã có hoặc planner theo lô] --> B[Danh sách cảnh]
 C[File do người dùng chọn] --> D[Kiểm tra file và quyền]
 F[Stock tùy chọn] --> G[Duyệt ứng viên] --> D
 H[Sơ đồ theo preset] --> D
 B --> I[Liên kết theo ID]
 D --> I
 I --> J[VideoScript + asset_index]
 V[Nhánh VLM cũ khi chọn] --> J
 J --> K[plan_visuals và initialize_storyboard]
 K --> L[Edge TTS và đo thời lượng]
 L --> M[FrameProcessor + Playwright + FFmpeg]
 M --> N[post_production và lịch sử]
~~~

Dùng lại context.script → matched_scenes → StoryboardFrame tại :374–430,499–529. Đối với manifest, tạo index từ file đã probe, asset_path trong JSON chỉ là tên logic, thay bằng đường dẫn staging sau khi kiểm tra. image_prompt=None và khóa api_video_workflow. Dùng đúng chữ, không chạy B5. Nếu giữ mô tả tự nhập để model tự chọn thì chỉ bỏ phân tích, vẫn cần B5. Lưu plan và provenance cạnh storyboard theo task, không đưa credentials vào lịch sử.

## 23. Minimum Viable Implementation — Mức nhỏ nhất

|Mức|Kết quả và điều kiện|
|---|---|
|Đã có, không sửa file|Giữ MP4/audio làm bản nháp, có thể phủ tư liệu thủ công bên ngoài bằng FFmpeg đã cài nếu có nguồn hợp lệ. Trong UI, đổi template, trường nhận diện, giọng, fixed và title. Nếu chấp nhận backend có thể dùng ảnh/video sinh, Custom Media qua phân tích. Chưa có chế độ UI ghép đúng 10 file local không VLM.|
|Chỉ một mẫu mới cho ảnh|**PROPOSED** · templates/1080x1920/static_zayden.html dùng slot index (S/frame_processor.py:356–375 đưa frame.index+1, Standard:267–270 đánh số từ 0, video_healing:153–159 có tiền lệ) để chọn từ 10 ảnh local chuẩn hóa scene_1.png…scene_10.png. Dùng URI cố định đã duyệt hoặc nội dung nhúng, không lấy đường dẫn từ narration. Kiểm tra template_params không đè index, preview có thể thiếu index. Không tự đổi URI như static_sky.svg (S/frame_html.py:427–430). Thử đầu/giữa/cuối. Cách này phụ thuộc thư mục, khó báo file thiếu, không giữ video động.|
|Ít Python để làm clip thật lặp lại|§24 M1–M3. Chọn file đúng tỷ lệ, đủ dài, một câu mỗi cảnh. Template ảnh và overlay đơn giản. Cắt thẳng, không cần thêm provider hay zoompan.|
|Sau khi chạy ổn|Sửa gap, caption, bổ sung ngang, preset sơ đồ, rồi mới cân nhắc stock.|
|Chi phí lớn, hoãn|NLE nhiều track, editor keyframe, renderer WebGL tổng quát, huấn luyện model, orchestrator nhiều Agent, tự động chuyển dịch vụ.|

**Điểm chốt** · Xác minh ảnh theo index là lối thử nhỏ nhất cho still, không coi là chức năng đã chạy. Nếu mục tiêu có footage thực, bỏ bước mẫu thử, làm thẳng manifest, tránh phải duy trì hai hệ đặt tên.

## 24. Exact File-Level Change Plan — Kế hoạch thay đổi, chưa áp dụng

**PROPOSED** · Tên viết tắt theo §2. Không sửa pyproject.toml, uv.lock, Agent runner, API provider, router hoặc pipeline Standard để làm M1–M3. Dùng thư viện chuẩn, Pydantic, HTTPX, FFmpeg và Playwright đang có. Không dùng cờ cấu hình toàn cục cho tác vụ tạm. Các tệp sau là kế hoạch.

|Mốc|Tạo / sửa cụ thể|Giao diện, rủi ro và tiêu chí riêng|
|---|---|---|
|M0 tùy chọn|Tạo templates/1080x1920/static_zayden.html như §23, chọn trong C/style_config.py:325–529 không sửa UI|Tĩnh, nguồn tin cậy, phải có 10 hình khác nhau khi bỏ vùng chữ. Nếu không giải được URI thì chuyển M1.|
|M1 nhập|Sửa P/pipelines/asset_based.py:58–71,89–151,166–205,321–397,434–488,677,785–792. Tạo tests/test_asset_manifest.py|Thêm tham số theo job manifest: VideoScript hoặc None qua kwargs. Hàm bind_manifest(script: VideoScript, files: dict[str,Path]) trả script đã bind và index theo path. Tạo task như cũ. Nhánh manifest trả sớm ở setup sau validation và generate_content sau gán script. Giữ determine_title, plan_visuals, produce_assets, post_production, finalize. Không cho I2V, an toàn tên output. Không có manifest phải qua luồng cũ.|
|M2 UI|Sửa web/pipelines/asset_based.py:91–168,168–414,475–593 và web/i18n/locales/en_US.json, web/i18n/locales/zh_CN.json|Radio phân tích hoặc danh sách đã ghép. Upload JSON + multi-file, bảng thứ tự, đổi file, reuse rõ ràng, báo thiếu trước chạy. Giữ voice/speed/BGM :414–465. Local bỏ riêng validate LLM :502 và kiểm tra model phân tích, P/config/manager.py:105–107 → schema.py:135–146 vốn chỉ kiểm LLM. Không bỏ điều kiện nhánh cũ. Đổi tên lưu UUID, map tên gốc duy nhất.|
|M3 hình|Tạo templates/1080x1920/asset_zayden.html và tests/test_local_composition.py. Sửa P/pipelines/asset_based.py:463–488 và S/frame_processor.py:339–380|Danh sách template cho phép theo job, mặc định cũ với job cũ. Chỉ ở mẫu mới truyền image rỗng khi clip, img khi ảnh, giữ video_path cho overlay. Brand qua template_params, title chỉ mở đầu, text gọn, không che UI. Kiểm tra PNG alpha và clip chuyển động. Nếu khác fps/timebase, chuẩn hóa trước nhập, chỉ sửa S/video.py:514–591,601–667 nếu kiểm thử phát hiện lỗi.|
|M4 tiếng Anh và thời gian|Sửa P/prompts/topic_narration.py:22–37, P/utils/content_generators.py:135–170, P/pipelines/asset_based.py:499–512,585–673. Tạo P/utils/narration_timing.py, tests/test_narration_timing.py|normalize_narration(text: str, language: str) → str trước khi tạo frame. trim_edges(src: Path, dst: Path, gap_ms: int) → float giây sau probe, tùy chọn theo job ở W/asset_based.py và hai locale M2. Giữ nguyên mặc định. Test không nuốt phụ âm. Sửa thủ công trong manifest trước nếu hoãn M4.|
|M5 ngang|Thêm templates/1920x1080/asset_zayden.html, sửa allowlist M2–M3 và tests/test_local_composition.py|Giữ UI chọn tỷ lệ, cùng palette. Chạy demo 16:9, text editor không bị cắt. Không tự ép ngang thành dọc.|
|M6 planner và hình giải thích|Tạo P/prompts/visual_plan.py, P/models/visual_plan.py, S/visual_plan.py, templates/1080x1920/static_zayden_flow.html và tests/test_visual_plan.py. Sửa W/asset_based.py, hai locale M2|async plan(topic: str, n: int, language: str) → VisualPlan qua core.llm. render_card(scene, output: Path) qua HTMLFrameGenerator.generate_frame. Chỉ hiện khi bật, validate schema và giá trị, trả PNG vào M1 sau duyệt. Một lượt cho 10 cảnh.|
|M7 stock nếu cần|Tạo S/stock_media.py, tests/test_stock_media.py. Sửa W/asset_based.py, locale M2 và P/pipelines/asset_based.py phần finalize để lưu nguồn|Pexels trước. async search(query: str, orientation: str) → list[Candidate], async fetch_selected(candidate, directory: Path) → Path. Key qua biến môi trường mới PEXELS_API_KEY chỉ khi bật, UI ghi công và duyệt, mock HTTP và kiểm TTL. Không multi-provider ngay.|
|M8 có nhu cầu mới làm|Sửa P/utils/tts_util.py:154–180, P/pipelines/asset_based.py:585–673, S/video.py:601–667, W/asset_based.py và locale M2. Tạo P/utils/subtitle_cues.py, tests/test_subtitle_cues.py|Callback boundary tùy chọn, build_cues(events, offsets) → danh sách cue, export rồi mới thử ASS. Preset zoompan chỉ ảnh không chữ, lớp caption riêng nếu zoom. Kiểm tra sync và chi phí, không thay mặc định.|

Ví dụ M1 dùng trực tiếp schema SceneScript/VideoScript :58–69. duration là số nguyên dương dự kiến, không ép tốc độ. Để nhập dạng đơn giản, UI có thể chuyển id → scene_number, narration → narrations một phần tử, asset → asset_path và ước lượng duration. Loại lấy từ file hợp lệ, không tin media_type do client gửi. Unique scene_number, kiểm tra 1–5 câu thật sự như :379–384 vì Field mô tả chưa đủ.

~~~json
{"scenes":[{"scene_number":1,"asset_path":"scene_001.mp4","narrations":["That shortcut your phone suggested this morning? AI probably helped you dodge a traffic jam"],"duration":7}]}
~~~

## 25. Testing and Acceptance Criteria — Kế hoạch kiểm thử

**PROPOSED** · Chưa chạy các test tương lai trong audit. Tận dụng tests/test_agent_provider.py:88–199 (B5, JSON, lỗi, REST, snapshot, markup và process), tests/test_agent_ui.py:13,31 (UI), tests/verify_agent_video.py:84–100 (replay). tests/check_agent_media.py:11–42 kiểm RMS và tìm PNG gần nhất giữa cảnh cho video tĩnh. Không dùng tiêu chí trùng PNG cho clip chuyển động hoặc giả định AssetBased luôn ghi final.mp4. Dùng context.final_video_path và kiểm tra tệp thực vì P/pipelines/asset_based.py:785–815 đặt tên theo title/task, :910–917 có thể chỉ log lỗi persistence.

|Bộ kiểm tra offline|Đầu vào và điều kiện đạt có thể tự động hóa|
|---|---|
|M1 contract|Trộn thứ tự upload, tên Unicode, file cùng basename, scene ID trùng/thiếu, số âm, 0/6 câu, path ngoài root, file mất sau preview. So hash và path của từng frame với lựa chọn. Từ chối trước TTS, phân biệt lặp file có xác nhận và ID cảnh trùng.|
|Media|Ảnh, clip có/không tiếng, mixed, file hỏng, giả đuôi, codec lạ, SVG không tin cậy, rotated/VFR, ngang trong dọc, rất lớn. Probe và decode mẫu, kiểm SAR, fps, crop/pad, không méo, không âm gốc khi thay. File lỗi báo đúng cảnh.|
|Timeline|Nguồn ngắn, bằng, hơn 0,2 và hơn 1 s. Kiểm trim, freeze và khoảng đen theo chính sách. Test MP3 ghép, cue đơn điệu trong giới hạn, chênh audio/video từng đoạn và toàn phim. Đề xuất master lệch ≤0,15 s và miệng đọc/caption không trôi quá 0,2 s. Nếu vượt, xem lại keyframe trim, padding, timebase trước khi nới chuẩn.|
|Hình|Lấy mẫu 20/50/80% theo mốc segment thật, so ROI ngoài caption/logo với nguồn đã resize/crop. So MAD hoặc perceptual hash, đo biến thiên trong clip và giữa cảnh. Có control toàn đen, ảnh trắng, freeze và video chỉ đổi chữ. Dùng blackdetect/freezedetect nếu build có, hoặc thống kê luma và variance. Đánh dấu cần duyệt nếu cảnh tĩnh có chủ đích.|
|HTML và chữ|Playwright kiểm document.fonts.ready, naturalWidth, bounding box, scrollWidth/Height so vùng chứa, alpha overlay, rò CDN, footer, title, logo và vùng an toàn. Thử 2 tỷ lệ, URL dài, “who’s”, “don't”, 3.14, U.S., dấu toàn chiều rộng và chuỗi giống markup. Không vỡ câu, không chạy script do dữ liệu chèn.|
|Lỗi và chi phí|Mock 401/403/429, timeout, empty result, redirect, mạng rớt, file dở, quota, cancel khi chờ/download/FFmpeg. Kiểm không rò temp, browser, process con, không retry auth hoặc submit trùng. Giữ file nguồn và plan. Spy cấm OpenAI, VLM, kit.execute, APIProviderMediaService trong local. Chạy lại nhánh API bằng mock và B5 cũ.|
|Nội dung|So ID, từ khóa, số liệu và provenance với bản duyệt. Kiểm bằng người về đúng nghĩa, quyền, lỗi fact, nhịp, độ nghe rõ, continuity và thông tin riêng tư. Hash khác không chứng minh minh họa hữu ích.|

**E2E sau khi được phép triển khai**

1. Offline dùng fixture lời của V, 10 file quyền rõ, ít nhất 2 clip có chuyển động biết trước, vài screenshot và sơ đồ. Bắt mọi lời gọi mạng ngoài mock. Kiểm chứng 10 mapping kể cả khi upload ngược thứ tự. Lưu lại trường hợp 1 clip, 1 ảnh và 1 overlay trước khi thử cả 10.
2. Tách lần live. Dùng title The AI Revolution, cùng topic §21, provider Codex, 10 câu tiếng Anh qua B1 hoặc M6, đúng một lần thành công rồi khóa JSON. Chạy lại cùng JSON phải có 0 lượt mới. Nếu ưu tiên tái sử dụng video hiện tại thì dùng luôn JSON đã có và ghi chính xác 0 mới. Không đánh đồng replay với kiểm thử live. Bật Edge en-US-GuyNeural 1.0, không BGM, không phân tích/generation, không server local ngoài ứng dụng. Kiểm đếm cả provider và request qua spy, không chỉ dựa vào thiếu API key.
3. Đòi MP4 H.264 + AAC 1080×1920, decode toàn bộ không lỗi, 10 đoạn, không âm rỗng, không khung trắng/đen ngoài chủ ý, review cảnh ở điện thoại. Mục tiêu khoảng 60 s, bám theo tổng lời sau trim, không đệm để đạt 60 s. 10/10 có minh họa phân biệt về nội dung ngoài chữ, clip không bị thay bằng poster. Giữ nhận diện Zayden và vùng đọc ổn định. Rerun không đổi mapping. Kiểm tra 1920×1080 riêng trước khi nhận long-form.
4. Lệnh đọc mẫu cho bước nghiệm thu sau này, thay đường dẫn theo job. Đối chiếu thời lượng và decode cùng lúc với storyboard, không chỉ kiểm tra exit code.

~~~powershell
ffprobe -v error -show_streams -show_format -of json "PATH_TO_MASTER.mp4"
ffmpeg -v error -xerror -i "PATH_TO_MASTER.mp4" -map 0:v:0 -map 0:a:0 -f null -
ffmpeg -hide_banner -i "PATH_TO_MASTER.mp4" -vn -af "silencedetect=n=-40dB:d=0.6" -f null -
~~~

## 26. Implementation Roadmap — Giới hạn đầu tư

**ESTIMATED / PROPOSED** · Người-ngày phát triển cho một người quen code, không tính xin quyền hay quay tư liệu. Chi phí vận hành là khoản thêm so với tài khoản và thiết bị đang có, không bảo đảm miễn phí thuê bao hoặc TTS mãi mãi.

|Pha và mục tiêu|Bàn giao, phụ thuộc|Công và rủi ro|Kiểm thử và điểm dừng|Tiền phát sinh và phần hoãn|
|---|---|---|---|---|
|0 · Dựng thử ngay|Chốt lời, shot list §21, 10 file đã duyệt, đổi tham số thương hiệu và giọng. Không thay ứng dụng. Có thể ghép phủ ngoài UI hoặc dùng backend hiện có nếu chấp nhận.|0 ngày code, khoảng 0,5–2 ngày biên tập tùy tư liệu. Rủi ro thiếu quyền, UI không gắn file trực tiếp.|Kiểm thử thủ công 3 cảnh đại diện, xem dọc thật. Nếu chưa có hình đủ nghĩa, ưu tiên thu hình.|Không cần phí media nếu tự làm. Hoãn backend, stock và automation.|
|1 · Một Short dùng lại quy trình|M1–M3, lời đã chuẩn hóa thủ công, nguồn được cắt sẵn, Edge, Chromium, FFmpeg. M0 một mẫu 0,25–1 ngày nếu chỉ cần ảnh.|2–5 ngày với clip. Rủi ro alpha, VFR, concat, UI rerun. Thêm 1–2 ngày nếu cần M4 trim.|Bộ test M1–M3 và E2E §25, 10 cảnh duyệt được, không gọi VLM. Dừng để xuất bản thử.|0 phí API hình bắt buộc. Hoãn timestamp từ, hiệu ứng và planner mới.|
|2 · Mở rộng có chọn lọc|M5 ngang 1–2 ngày. Sau vài bài, M6 nếu lặp sơ đồ, M7 nếu thiếu B-roll. Chỉ làm một nguồn trước.|M6 khoảng 3–6, M7 khoảng 3–6 ngày thêm. Rủi ro schema, cache và quyền.|Test clip demo ngang, replay một chương, audit nguồn và thay file từng cảnh. Chỉ giữ tính năng giảm thời gian duyệt.|Có thể trong quota hiện có, phụ thuộc tài khoản. Hoãn provider thứ hai.|
|3 · Tùy nhu cầu đã đo|M8 cue, motion preset. Chỉ nghiên cứu capture có clock nếu clip chuẩn bị sẵn không đủ.|2–5 ngày cho một preset hoặc cue đơn giản, 5–12 ngày cho thử nghiệm capture cô lập. Rủi ro drift, CPU và RAM.|So A/B 3 đoạn, đo render và RAM, chỉ nhận nếu tốt hơn và không giảm khả năng chạy lặp.|CPU, đĩa, không bắt buộc API. Hoãn vô thời hạn editor, model và avatar tùy biến.|

**Dừng đầu tư mặc định sau pha 1 + M5** khi có một Short và một tutorial ngang dùng đúng file, có thể thay một cảnh mà không viết lại lời, không cần phí media và biên tập viên duyệt được. Việc chỉ render lại riêng một segment là tối ưu khác, không phải điều kiện dừng. Ghi thời gian tìm asset so với thời gian encode qua vài lần xuất bản rồi mới quyết định có cần M6/M7.

## 27. Final Verdict — Hai mươi câu trả lời

Phân loại kế thừa bằng chứng từng mục trích dẫn. Quyết định sản xuất là **PROPOSED**.

1. **Upstream tạo hình phong phú thế nào?** Dùng ảnh/clip qua API, graph và file người dùng, ghép overlay HTML và tiếng, có đường riêng cho avatar, I2V và transfer (§4,6–10).
2. **Vì sao video tĩnh?** static bỏ prompt/media, cùng nền và bố cục, một PNG lặp tới hết audio (§5).
3. **Codex có làm mất hình?** Không thấy cắt khả năng dựng gốc. Escape, validation ID và retry đã đổi, cần regression test với template/response cũ (§4).
4. **Dùng ngay không sửa code?** Có nếu dùng backend phù hợp hoặc tự phủ clip bằng công cụ đã có ngoài UI. Với yêu cầu gắn chính xác local không VLM trong UI thì chưa (§23).
5. **Custom Media gốc bỏ cả API thương mại và VLM?** Không có chế độ trực tiếp này. Graph tự quản có thể tránh thương mại nhưng vẫn thực hiện phân tích (§8,11).
6. **Thêm stock không viết lại pipeline?** Có. Tìm và duyệt trước khi bind, dùng file local như asset thường (§12,22).
7. **Agent tạo file ảnh thật?** Codex CLI và Copilot CLI có tài liệu chính thức. Antigravity có tên tool trong tài liệu, headless chưa xác minh. Không xác nhận entitlement hoặc chi phí bằng help. Runner hiện tại không tạo ảnh (§13).
8. **SVG/HTML/animation không cần image API?** Có thể viết source/spec bằng text, cần kiểm duyệt và render riêng. Ưu tiên spec (§14).
9. **Playwright hiện giữ animation?** Không. Browser chạy trang nhưng pipeline lấy một trạng thái. Cần capture nhiều frame hoặc clip riêng (§9).
10. **Thay đổi nhỏ nhất để có motion?** Dùng clip có chuyển động bên dưới overlay. Riêng ảnh cần thêm filter zoompan hoặc chuẩn bị clip trước (§10).
11. **Hợp laptop nhất?** Chọn file tự quay và minh họa nhẹ, xử lý tuần tự, ưu tiên tỷ lệ đúng ngay từ nguồn (§19).
12. **Chất lượng trên chi phí lặp?** Demo thật và hình giải thích tái dùng, tự kiểm nguồn. Lợi thế phụ thuộc công biên tập và có sẵn asset (§20).
13. **Bao nhiêu lượt?** Video này 0 lượt thêm nếu dùng lại lời. Mục tiêu một lượt mới cho Short 10 cảnh có title, 4/8 nếu chia phim dài thành batch 10. UI Standard ảnh/video còn bước prompt. Lượt stock, VLM, TTS tính riêng (§19).
14. **Dùng lại gì?** Codex/API, VideoScript, StoryboardFrame, AssetBasedPipeline, Edge, FrameProcessor, HTMLFrameGenerator, VideoService, output và lịch sử (§3,22).
15. **Tránh làm gì?** Tránh tự xây timeline đa track, diffusion stack, general animation engine hay cho Agent quyền chạy mã trên repo (§14,18).
16. **Sửa gì cho video kế?** Ghép 10 tư liệu có quyền theo §21. Với footage làm M1–M3, sửa punctuation tiếng Anh trong bản nhập, chọn giọng và tắt I2V. M0 chỉ cho bản thử toàn ảnh (§24).
17. **Còn giới hạn gì?** Khó tự đánh giá ý nghĩa, quyền, safe zone, đồng nhất và cue, TTS cần mạng, long-form cần thử drift và tài nguyên (§16,19,28).
18. **Nền tảng dài hạn?** Phù hợp sản xuất nội dung tuyến tính có lời theo cảnh và template. Demo dài cần chuẩn bị clip và duyệt chương, chưa đủ cho dựng nhiều track chính xác từng frame (§3,6).
19. **Nhanh nhất để đăng?** Giữ lời đã xác minh, quay hoặc chọn file cho từng ý, xem thử cảnh bản đồ, tài liệu họp và checklist, rồi hoàn tất 10 cảnh, nghe và duyệt quyền. Không chờ tích hợp Agent media (§21,26).
20. **Một hướng duy nhất?** Nhập danh sách cảnh có file đã duyệt vào AssetBasedPipeline. Quyết định hình nằm trong tay người dựng, giữ nguyên hạ tầng, không phụ thuộc vào quota hình hoặc khả năng VLM (§20,22).

## 28. Remaining Unknowns — Điều chưa thể kết luận

- **UNVERIFIED** · Quyền gói, giá từng model, giới hạn tổ chức, khả năng tool hình ở đúng headless và kết quả binary. Không chạy inference, không test đăng nhập và không diễn giải help thành quyền sử dụng. APIProviderMediaService tại S/api_media.py:20,64–377 có source_urls để kiểm tra lại khi chọn dịch vụ, gồm [Alibaba video](https://help.aliyun.com/zh/model-studio/video-generate-edit-model/), [Kling T2V](https://klingai.com/document-api/apiReference/model/textToVideo), [Kling I2V](https://klingai.com/document-api/apiReference/model/imageToVideo), [Volcengine](https://www.volcengine.com/docs/82379/1520757). Đây là liên kết được code dẫn, không phải kết quả gọi thử. [OpenAI Images API](https://developers.openai.com/api/docs/guides/image-generation/) là bề mặt khác CLI.
- **UNVERIFIED** · Nội dung graph RunningHub phía server, custom nodes cài ở máy khác, khả năng từng checkpoint trên CPU, tốc độ decode/encode nhiều clip, áp lực nhiệt, peak RAM và Chromium khi capture động. Không tải model hoặc chạy workflow.
- **UNVERIFIED** · Quyền của tư liệu tương lai và từng font, tình trạng clip trong asset_default khi nhận URL video vào img, độ chính xác Edge boundary theo voice, sai lệch VFR/concat dài, hiệu quả M0 và M1–M8. Không truy cập VoiceSync hay repo khác.
- **VERIFIED_ARTIFACT** · Chỉ có bằng chứng video tĩnh cho kết luận định lượng. Chưa có video minh họa mới, test A/B, ảnh tạo bởi Agent hay bằng chứng người xem đánh giá. Các đề xuất không phải tính năng đã triển khai.
