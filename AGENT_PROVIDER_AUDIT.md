# Kiểm toán Pixelle-Video và phương án tích hợp Agent CLI

**Ngày 31/12/2026 · feature/agent-provider · 848b054e4fae40dabc62ec58e960b573e83793ac**

## 1. Kết luận để quyết định

**Có thể bỏ khóa API LLM thương mại.** Hiện đã có preset Ollama và đường dựng không gọi LLM khi dùng kịch bản cố định, tiêu đề có sẵn và mẫu tĩnh. WebUI vẫn kiểm tra đủ ba trường LLM. Chưa có provider Agent trong mã. Đề xuất thêm bộ định tuyến vào `LLMService` và triển khai Codex trước. Với 10 cảnh, phương án thử đầu tiên dùng chủ đề, tiêu đề nhập sẵn và mẫu tĩnh chỉ cần **một yêu cầu Agent**, 10 lần tổng hợp giọng đọc và dựng bằng CPU. Xem §2–5 và §10.

**Giới hạn quan trọng**. Một CLI đặt trên máy có thể dùng dịch vụ từ xa và tiêu hao hạn mức tài khoản. Cả ba CLI đều cần kiểm chứng chính sách chặn công cụ trước khi nhận dữ liệu không tin cậy. Không coi việc đăng nhập, chạy được một prompt hoặc đặt chế độ chỉ đọc là bảo đảm an toàn. VLM, sinh ảnh, sinh video và TTS có đường gọi riêng (§4).

**Phạm vi và bằng chứng**. Kiểm tra tĩnh 313 tệp được Git theo dõi, tìm trên toàn cây bằng `git ls-files`, `git grep` và đọc mã theo dòng, đối chiếu Python, template, workflow JSON, YAML, launcher, tài liệu và dependency. Tìm cả constructor, alias, callback, HTTP, SDK, stream, model, key, parser, retry và task. Không coi ví dụ trong docstring, README hoặc tên trong lockfile là lời gọi runtime. Không thể kiểm toán nội bộ workflow chỉ chứa ID, backend của nhà cung cấp hay cấu hình riêng bên ngoài Git. Không chạy pipeline, test suy luận, đăng nhập, truy vấn hạn mức hoặc đọc kho bí mật. Chỉ kiểm tra phiên bản, trợ giúp, đường dẫn và khả năng cục bộ. Không có số đo hiệu năng mới.

- **Xác nhận** ở §2–4 và §8 là kết quả đọc mã tại commit trên. Dòng đánh số từ 1. Trong bảng, `P/` = `pixelle_video/`, `S/` = `pixelle_video/services/`, `D/` = `pixelle_video/services/api_services/`, `W/` = `web/pipelines/`. Dòng tiếp theo cùng tệp được ghi rút gọn.
- **Ước tính** là số yêu cầu logic trên một video thành công, chưa tính các lần gọi nội bộ SDK, Agent, polling hoặc retry trừ khi ghi rõ. Mỗi dòng mô tả một tầng của cùng đường gọi, không cộng dồn các tầng.
- **Đề xuất** ở §5–10 chưa được triển khai. Các dữ kiện máy, thử thủ công và token do người dùng cung cấp được phân biệt với kiểm tra tại chỗ.

## 2. Luồng thực thi đã xác nhận

`web/state/session.py:78` chạy initialize. `web/pages/1_🎬_Home.py:45–84` chọn UI. `W/standard.py:47–84` ghép nội dung, BGM, kiểu trình bày. `web/components/output_preview.py:30–43,168,225,351` chạy đơn hoặc chuyển cho `SimpleBatchManager.execute_batch` tại `web/utils/batch_manager.py:38–113`, mỗi mục gọi lại generate_video. `api/dependencies.py:30–52` khởi tạo core dùng chung cho REST. `P/service.py:182–222,254–298` tạo dịch vụ, đăng ký standard/custom/asset_based và dispatch theo tên. `P/pipelines/base.py:54–64` giữ tham chiếu llm. UI tài sản lại tạo instance riêng tại `W/asset_based.py:515–518,569–584`.

```mermaid
flowchart TD
 UI[Streamlit] --> U[Standard đơn hoặc batch]
 API[FastAPI] --> V[Video sync hoặc async]
 API --> C[Chat và content]
 U --> Core[PixelleVideoCore.generate_video]
 V --> Core
 Core --> Std[Standard hoặc Custom]
 Core --> A[AssetBased]
 UI --> A
 UI --> H[Digital human / I2V / Action transfer]
 A --> X[API VLM hoặc ComfyKit]
 X --> AS[Mô tả và đường dẫn]
 AS --> L[LLMService]
 Std --> G[content_generators]
 C --> G
 C --> L
 G --> L
 H -->|digital có điều kiện| L
 L --> O[AsyncOpenAI chat.completions]
 Std --> B[Storyboard]
 A --> B
 B --> F[FrameProcessor]
 F --> T[Edge TTS hoặc ComfyKit]
 F -->|có prompt| M[MediaService]
 H --> M
 H --> K[Workflow trực tiếp]
 M --> K
 M --> R[API ảnh hoặc video]
 R -->|lỗi kiểm duyệt video| N[LLMService tạo riêng]
 N --> O
 F --> HTML[HTML và Chromium]
 HTML --> FF[FFmpeg đoạn và ghép]
 FF --> P[MP4 và lịch sử]
```

```mermaid
sequenceDiagram
 participant U as UI hoặc REST
 participant P as StandardPipeline
 participant L as LLMService
 participant F as FrameProcessor
 participant M as TTS và media
 participant R as Chromium và FFmpeg
 U->>P: text, mode, title, template, tham số
 alt generate
 P->>L: topic và số cảnh
 L-->>P: JSON narrations
 else fixed
 P->>P: Tách đoạn, dòng hoặc câu
 end
 opt Cần tiêu đề
 P->>L: text gốc
 L-->>P: Chuỗi tiêu đề
 end
 opt Template image hoặc video
 loop Mỗi lô tối đa 10 câu theo mặc định
 P->>L: narrations
 L-->>P: JSON image_prompts
 end
 end
 P->>P: Ghép narration và prompt theo chỉ số
 loop Từng frame
 P->>F: StoryboardFrame
 F->>M: Tổng hợp audio nếu thiếu
 opt Có image_prompt
 F->>M: Sinh media theo workflow
 opt API video bị từ chối thuộc nhóm có retry
 M->>L: Viết lại prompt qua instance riêng
 end
 end
 F->>R: HTML thành PNG và dựng đoạn
 F-->>P: video_segment_path
 end
 P->>R: Ghép đoạn, BGM tùy chọn
 P-->>U: VideoGenerationResult sau bước lưu
```

- `P/pipelines/linear.py:84–122` quy định thứ tự Standard. `standard.py:106–151,154–226,229–290` sinh lời kể hoặc tách kịch bản, quyết định tiêu đề, tạo prompt, ghép bằng zip. Phân tích chủ đề nằm trong prompt sinh lời kể. Không có lượt phân tích riêng. Fixed bỏ qua n_scenes, dùng `P/utils/content_generators.py:209–266`. Mẫu static_ bỏ qua media, image_ **và video_** dùng chung prompt ảnh (`P/utils/template_util.py:394–425`). `standard.py:175–220` tạm thay prefix cấu hình dùng chung, rủi ro khi chạy song song.
- `standard.py:294–405` dùng Semaphore và gather khi RunningHub cho phép, còn lại xử lý tuần tự. `S/frame_processor.py:77–142,151–193,197–315` dùng audio có sẵn hoặc TTS, điều kiện sinh media là image_prompt khác None, có thể sinh thêm ảnh đầu cho API video. `S/frame_processor.py:317–444` truyền title, narration, image/video vào HTML. `S/frame_html.py:311–331,417–465` dùng Chromium chụp PNG. Phụ đề là chữ trong template, ví dụ `templates/1080x1920/static_default.html:262`. Không thấy bước ASR, tạo SRT hay dịch độc lập. Prompt yêu cầu theo ngôn ngữ chủ đề và prompt ảnh bằng tiếng Anh (`P/prompts/topic_narration.py:22–34,68–71`, `image_generation.py:54–66,95–116`).
- `S/video.py:108–238,300–504,514–667,677–754` ghép, trộn tiếng, overlay hoặc dựng từ ảnh. `standard.py:409–462,501–513` hoàn tất và lưu metadata/storyboard. `P/pipelines/custom.py:187–213,232–245,321–380` tự tách dòng, luôn yêu cầu tiêu đề, chỉ tạo prompt khi loại image. Nhánh video không tương đương Standard.
- `P/pipelines/asset_based.py:144–156,185–288,301–320,345–392,414–439` phân tích tài sản trước, dùng video_title hoặc để trống, sinh toàn bộ kịch bản và chọn tài sản trong một lượt. `451–549,593–653,690–766,805–832,866–930` ghép câu cho phụ đề, đặt image_prompt=None, TTS từng câu, ghép audio, có thể chuyển ảnh thành video và dùng khung cuối, rồi dựng và lưu. Không có lượt LLM riêng để chọn media. UI chuyên biệt I2V, Action Transfer và Digital Human chạy dịch vụ hoặc workflow trực tiếp (§4).

## 3. Kiểm kê LLM văn bản và JSON

### Điểm ra mạng và kiểm tra kết nối

|ID và vị trí|Hợp đồng, nơi gọi và nơi dùng|Tần suất và khả năng thay thế|
|---|---|---|
|A0 · `S/llm_service.py:69–116,118–208,333–349` LLMService._get_config_value, _create_client, __call__, active|Đọc config_manager.config.llm động, cho phép override api_key/base_url/model, dùng dummy-key khi thiếu key, mặc định model gpt-3.5-turbo. Tạo AsyncOpenAI mỗi lần tại 116,163. Tại 188 gửi một user message, temperature, max_tokens, kwargs. Lấy choices[0].message.content, không phải str thì trả chuỗi rỗng. Phục vụ A1–A6 và B1–B4 dưới đây.|Một create cho mỗi yêu cầu thường. Định tuyến **trước dòng 163**. Agent trả đúng str, kiểm tra rỗng và từ chối override API. Không có retry rõ ràng ở tầng này, SDK có thể tự thử lại.|
|B0 · `S/llm_service.py:175–185,210–260,262–330` _call_with_structured_output, _get_json_schema_instruction, _parse_response_as_model|Khi có response_type, nối schema Pydantic vào prompt, gọi chat.completions.create tại 243 thay cho 188, đọc text rồi thử JSON trực tiếp, code fence, cặp ngoặc ngoài, model_validate. B5 nhận object.|Một lượt, không có sửa bằng model lần hai. Có thể thay bằng schema CLI và kiểm tra cục bộ. Chú thích beta.parse tại 176 không phản ánh lệnh thực thi.|
|G0 · `web/components/settings.py:145–192` render_advanced_settings → `P/utils/llm_util.py:25–54,73–96,111–130` _build_models_url, normalize_openai_base_url, fetch_available_models, test_llm_connection|Hai nút Load/Test kiểm tra có key và URL. HTTPX GET Bearer tới /models có sẵn, /models sau version hoặc /v1/models. Đọc data[].id, sort, trả list hoặc (success,message,count), timeout mặc định 10 s. Lỗi HTTP, mạng, timeout xử lý riêng.|0/video, 1 GET/lần bấm. Chỉ thử listing, không chứng minh quyền chat. Agent bỏ hẳn GET và dùng probe riêng. Không có kiểm tra key qua completion.|

Không thấy Responses API, client Anthropic/Gemini riêng cho chat, direct HTTP POST chat hay luồng trả token trong ứng dụng. `/responses` chỉ là hậu tố chuẩn hóa cùng /completions, /chat/completions và /models tại `P/utils/llm_util.py:39–51`. kwargs có thể được chuyển tiếp nhưng A0/B0 đều đọc một kết quả hoàn chỉnh. Hai OpenAI đồng bộ khác thuộc ảnh (§4). Ví dụ `P/__init__.py:25`, `P/service.py:56`, `S/llm_service.py:48–54,148–160` không chạy khi tạo video.

`P/llm_presets.py:22–60` khai báo Qwen `qwen-max` → https://dashscope.aliyuncs.com/compatible-mode/v1, OpenAI `gpt-4o` → https://api.openai.com/v1, Claude `claude-sonnet-4-5` → https://api.anthropic.com/v1/, DeepSeek `deepseek-chat` → https://api.deepseek.com, Ollama `llama3.2` → http://localhost:11434/v1 (key tương thích `ollama`), Moonshot `moonshot-v1-8k` → https://api.moonshot.cn/v1. Đây là preset OpenAI-compatible, chưa xác minh endpoint hay model đang hoạt động.

### Các nơi phát sinh yêu cầu

Trong bảng này `CG` là `pixelle_video/utils/content_generators.py`. Cặp số là temperature/max_tokens hiện truyền. A dùng text, B cần JSON. B1–B4 đi qua A0 dưới dạng **chuỗi**, chỉ B5 qua B0. Tất cả A/B có thể định tuyến Agent với các điều kiện sau.

|ID, hàm và dòng|Caller → đầu vào → đầu ra và consumer|Lượt/video, thay đổi và rủi ro|
|---|---|---|
|A1 · CG:27–92 generate_title, gọi 62. `P/prompts/title_generation.py:67`|StandardPipeline.determine_title `P/pipelines/standard.py:142–151`, CustomPipeline.__call__ :208 trong custom.py, REST R4 → nội dung gốc → title str 0.7/2000, bỏ dấu nháy, dấu cuối và giới hạn độ dài cho storyboard.|0 nếu Standard đã có title hoặc generate auto với ≤15 ký tự sau strip, direct cũng 0. Fixed thiếu title, generate dài thiếu title hoặc Custom mỗi video 1. Chặn lời dẫn và nhiều dòng.|
|A2 · `P/pipelines/custom.py:482–490` CustomPipeline._custom_prompt_generation|context → prompt → chuỗi 0.7/500, trả caller. Không tìm thấy caller runtime.|0, 1 nếu gọi trực tiếp. Giữ hợp đồng text. Phần sinh narration tại 216–221 là comment.|
|A3 · `W/digital_human.py:424,511,545–604` DigitalHumanPipelineUI._render_output_preview → generate_digital_human_video|API video, thiếu goods_text và không phải customize → goods_title → quảng cáo tiếng Trung ≤80 ký tự, 0.7/300 → generate_api_digital_human, TTS tùy cấu hình và media.|0 hoặc 1. Chặn markup, kiểm tra độ dài và ngôn ngữ.|
|A4 · cùng tệp :684–704,791–829,853–869, cùng callback|Nhánh không dùng API video, thiếu copy và có api_image_workflow → cùng prompt tại 808 sau sinh ảnh → TTS và workflow video. Nếu dùng workflow ghép ở 825 thì lấy texts[0].|0 hoặc 1, loại trừ A3. Dùng chung helper. Không thể đổi nội bộ workflow chỉ bằng đổi provider.|
|A5 · `S/api_media.py:511–580,582–632,634–667` APIProviderMediaService._generate_video → _neutralize_video_prompt|Sau lỗi content inspection phù hợp, khởi tạo LLMService mới tại 619, gọi tại 620. Prompt video → text trung tính 0.2/500 → clean → thử lại cùng video. Khi lỗi hoặc rỗng dùng _fallback_neutralize_prompt cục bộ.|0 bình thường, mặc định tối đa 1 mỗi clip lỗi, chỉnh được bằng prompt_safety_retries. Dùng cùng provider đã khóa cho job. Không nuốt lỗi auth/quota hoặc tự gửi lại job tính phí. Tôn trọng từ chối của nhà cung cấp.|
|A6 · REST R1 bên dưới|Prompt tùy ý → A0 → JSON bao text.|0 tự động, 1/request. Bề mặt rủi ro lớn nhất nếu Agent có công cụ.|
|B1 · CG:95–151 generate_narrations_from_topic, gọi 126. `P/prompts/topic_narration.py:134`|Standard.generate_content :116 hoặc R2 → topic, n_scenes, min/max_words → `{"narrations":[str]}` 0.8/2000 → lời kể theo cảnh.|1 generate, 0 fixed. Thừa bị cắt, thiếu báo lỗi. Xác minh từng phần tử là chuỗi không rỗng.|
|B2 · CG:153–207 generate_narrations_from_content, gọi 184. `P/prompts/content_narration.py:80`|Nội dung có sẵn và số cảnh → viết lại thành cùng JSON và quy tắc B1, 0.8/2000 → list trả caller.|0 trong pipeline có sẵn, 1 nếu gọi utility. Không nhầm với fixed.|
|B3 · CG:269–369 generate_image_prompts, gọi 317. `P/prompts/image_generation.py:120`|Standard.plan_visuals :200, Custom.__call__ :236 hoặc R3 → list lời kể, giới hạn từ → `{"image_prompts":[str]}` 0.7/8192 → ghép prefix và gắn frame theo thứ tự.|1/lô 10 mặc định, 0 static. Sai số lượng hoặc JSONDecodeError thử tối đa 3 lần tổng cộng mỗi lô, thiếu key là KeyError, không cùng nhánh retry. Giữ thứ tự, kiểm tra tiếng Anh.|
|B4 · CG:372–461 generate_video_prompts, gọi 420. `P/prompts/video_generation.py:102`|List lời kể → `{"video_prompts":[str]}` 0.7/8192 → list trả caller.|0 hiện tại, 1/lô 10 nếu dùng, tối đa 3 lần. catch Exception tại 454 có thể lặp lỗi vĩnh viễn. Thu hẹp loại lỗi.|
|B5 · `P/pipelines/asset_based.py:57–67,322–392,427–434` AssetBasedPipeline.generate_content, gọi 365. `P/prompts/asset_script_generation.py:54`|intent, duration mặc định 30, title, đường dẫn và mô tả → VideoScript 0.8/4000. scenes là list SceneScript gồm scene_number:int, asset_path:str, narrations:list[str], duration:int → plan_visuals và initialize_storyboard.|1/video sau phân tích. Mô tả 1–5 câu trong Field chưa cưỡng chế. Hiện thử basename rồi lấy tài sản đầu nếu sai. Thay đường dẫn bằng ID ánh xạ, chặn sai ID và trùng tên.|

CG:464–502 thử JSON, fence, regex đặc thù narrations/image_prompts, không bao phủ video_prompts ở nhánh regex. Không có lượt sửa JSON độc lập. `P/prompts/style_conversion.py:35–52` chỉ format chuỗi, được export tại `P/prompts/__init__.py:30,41`, không tìm thấy lời gọi suy luận.

### REST và nền

`api/config.py:42` và `api/app.py:127–135` đặt prefix /api. Các đường sau là POST, dùng cùng core. Không thấy route chọn provider hay liệt kê model chat.

|Mã, route và handler|Dữ liệu và downstream|Số lượt và tác động|
|---|---|---|
|R1 /llm/chat · `api/routers/llm.py:26–59` llm_chat, `api/schemas/llm.py:21–37`|prompt, temperature, max_tokens → A0 → content và tokens_used=None|1/request. Giữ envelope, báo giới hạn sampling, loại log prompt và detail=str(e).|
|R2 /content/narration · `api/routers/content.py:40–71` generate_narration|text, n_scenes, min_words, max_words → B1 → narrations|1/request, không tự gọi khi dựng video.|
|R3 /content/image-prompt · cùng tệp :78–107 generate_image_prompt|narrations và min/max_words → B3 → image_prompts|Theo lô, không tạo ảnh.|
|R4 /content/title · cùng tệp :114–145 generate_title_endpoint|text → A1 strategy=llm → title|1/request kể cả text ngắn.|
|R5 /video/generate/sync và /video/generate/async · `api/routers/video.py:88–176,178–282` generate_video_sync, generate_video_async → execute_video_generation|VideoGenerateRequest (`api/schemas/video.py:28–75`) → generate_video :159,263 theo Standard mặc định → kết quả hoặc task ID. Cần chỉ rõ frame_template. Không truyền provider hay pipeline từ request.|Theo §6, không cộng R1–R4. Chốt cấu hình lúc nhận job, gồm cả khi xếp hàng.|

`api/tasks/manager.py:105–150,209–235` TaskManager.execute_task dùng asyncio.create_task, cancel_task gọi future.cancel qua DELETE `api/routers/tasks.py:78–79`. Hủy coroutine chưa bảo đảm dừng cây process. Vòng cleanup :46–64,238–249 không gọi model. Không suy ra có hàng đợi Agent từ cơ chế task này.

## 4. Phân loại phần AI còn lại

A = text và B = JSON tại §3. C = hiểu ảnh/video. D = tạo ảnh. E = tạo video. F = giọng nói. G = dịch vụ phụ trợ và workflow đóng. **Giữ nguyên C–G trong MVP**. Một Agent có khả năng đọc ảnh vẫn cần adapter riêng cho C. Không dùng văn bản trả về thay cho tệp media.

|Nhóm và đường gọi có dòng nguồn|Đầu vào → kết quả và bên nhận|Tần suất, giới hạn|
|---|---|---|
|C1 · `P/pipelines/asset_based.py:225–265` setup_environment → `S/api_asset_analysis.py:28–35,63–90,90–134,141–173` APIAssetAnalysisService.list_models, analyze_image, analyze_video, __call__, _query_vlm|UI `W/asset_based.py:206–212,265–275,466–468,569–584` lọc danh sách khai báo theo key, không GET. Chọn rõ qwen3.7-plus, qwen3.6-plus, qwen3.6-flash hoặc qwen3.5-omni-plus. Prompt và đường dẫn ảnh/video → asyncio.to_thread → mô tả strip khác rỗng vào asset_index → B5.|1 mỗi tài sản hợp lệ khi source=api. Key DashScope độc lập. __call__ tự phân loại file nếu gọi trực tiếp.|
|C1 tiếp · `D/vlm_client.py:10–28,34–70` VLM.query → `D/vlm_dashscope.py:21–39,52–80` QwenVLClient.chat|Đổi đường dẫn sang URL, một user message gồm text và image/video → MultiModalConversation.call :64, enable_thinking=False, stream=False ở caller. HTTP 200 lấy choices[0].message.content[0].text hoặc phần tử đầu, tầng trên ép str.|Cùng lượt C1. base_url truyền vào constructor nhưng dòng 30 chỉ gán api_key, không thấy áp base_url tại đây. Tránh phụ thuộc trạng thái DashScope toàn cục (`D/image_dashscope.py:31–32`). Kiểm tra loại output trước khi dùng.|
|C2 · `P/pipelines/asset_based.py:234,259` → `S/image_analysis.py:66,118–149,152–183` ImageAnalysisService.__call__ và `S/video_analysis.py:66,118–149,152–190` VideoAnalysisService.__call__|Đường dẫn và source/workflow → ComfyKit.execute → text node hoặc tải file txt bằng aiohttp, video còn đọc result.texts → asset_index. Video lỗi được gán mô tả chung :273–280, ảnh không có catch tương ứng.|1 workflow/tài sản thay C1. `workflows/selfhost/analyse_image.json:26,39` và `analyse_video.json:33,46` dùng AILab_QwenVL, Qwen3-VL-8B-Instruct. Không bảo đảm chạy tốt trên 16 GB.|
|D/E chung · `S/media.py:118,211–274` MediaService.__call__ → `S/api_media.py:382–459,469–501,511–580,668–701` APIProviderMediaService.list_workflows, resolve_workflow, __call__, _generate_image/video|prompt, workflow, kích thước, thời lượng, tham chiếu → api/provider/model qua client đồng bộ trong to_thread hoặc kit.execute → MediaResult type, url, duration → FrameProcessor._step_generate_media :242–274, _download_media :464–487, hoặc UI.|0 static, thường 1/cảnh media. Có thể thêm 1 ảnh đầu/cảnh ở :280–310, hoặc 1 clip/ảnh tài sản được animate tại `P/pipelines/asset_based.py:695–718`. A5 chỉ khi API video lỗi.|
|D1 · `D/image_client.py:93,250,261` ImageClient.generate_image → `D/image_dashscope.py:94–104,136–159` DashScopeClient.generate_image/edit_image|Prompt và tùy chọn ảnh nguồn → ImageGeneration.call → URL và tệp ảnh cho D/E chung.|1/job ảnh DashScope, giữ SDK.|
|D2 · `D/image_client.py:81–84,218` → `D/image_gpt.py:31–46,65–137,139–143` ImageGPT.generate_image(s)|OpenAI đồng bộ images.generate :91, prompt và tối đa 6 ảnh tham chiếu mã hóa → b64_json hoặc URL → file/chuỗi. generate_images lặp theo count.|1/job đơn. max_attempts=10 nhưng except sleep rồi break :129–136, không dự toán 10 lần. Khóa OpenAI ảnh vẫn cần nếu chọn D2.|
|D3 · `D/image_client.py:193` → `D/image_seedream.py:58–76,78,188–211,223–237` SeedreamClient.generate_image|OpenAI đồng bộ trỏ ARK, images.generate :193 hoặc :202 với/không có ảnh, response_format=url → tải file.|1/job, hai nhánh loại trừ nhau.|
|E1 · `D/video_client.py:95,231–256` VideoClient.generate_video → _generate_wan → `D/video_dashscope.py:80–111,127,223,259,290,325,355,378,405` DashscopeVideoClient.generate_video|Text, ảnh, video và tùy chọn → một nhánh VideoSynthesis.call → wait nếu cần → GET video lưu file.|1 submit logic/clip. _with_network_retry mặc định 5 lần cho thao tác được bọc. Tách submit, chờ và tải.|
|E2 · `D/video_client.py:279–294` _generate_kling → `D/video_kling.py:24,39–49,153–238,265–334,344` KlingVideoClient.generate_video|_submit_task POST /v1/videos/{endpoint}, _query_task và _poll_until_done GET theo task_id, _download_video → file.|1 job/clip, nhiều GET. Retry cả POST với 502/503/504, total=3 mặc định, có nguy cơ submit trùng.|
|E3 · `D/video_client.py:307–322` _generate_seedance → `D/video_seedance.py:29,47,80–125,144–171` SeedanceVideoClient.generate_video|_submit_task POST /contents/generations/tasks, _poll_until_done GET theo ID, _download_video → file.|1 job/clip, mặc định tối đa 120 poll cách 5 s.|
|F · `S/frame_processor.py:151–193`, `P/pipelines/asset_based.py:601–610` → `S/tts_service.py:65,115–141,183–191,197,243–255,303–304` TTSService.__call__|text, voice, speed → _call_local_tts → `P/utils/tts_util.py:34–36,131–217` edge_tts → Communicate.stream audio ra MP3. Hoặc _call_comfyui_workflow với workflow/ref_audio → kit.execute → audio local hoặc tải.|1/cảnh thiếu audio, AssetBased 1/câu. Edge tối đa 6 lần với lỗi được retry, backoff và jitter. list_voices :253–340 gọi SDK :305, 0 mặc định. “local” cần mạng, xem `.venv/Lib/site-packages/edge_tts/constants.py:3,6–7` trên máy (speech.platform.bing.com), `pyproject.toml:16`.|
|G · `D/image_processor.py:17,140–215,264–329,353` ImageProcessor.download_image, get_upload_policy, upload_file_to_oss, upload|GET tải ảnh, GET https://dashscope.aliyuncs.com/api/v1/uploads lấy policy, POST OSS nếu dùng upload. `S/comfy_base_service.py:259–278`, `P/service.py:107–168` cấu hình ComfyKit.|0 lượt chat, phụ thuộc tài sản. Phân biệt truyền dữ liệu, polling, kiểm tra và suy luận. Không cho phép upload ngầm trong Agent.|

**Danh mục cứng**. `S/api_media.py:23–62,64–378` ánh xạ capability theo provider và model. Ảnh gồm wan2.7-image, wan2.7-image-pro, wan2.6-t2i, gpt-image-2 và doubao-seedream-{5-0-260128,4-5-251128,4-0-250828}. Video gồm wan2.7-{t2v,i2v,r2v,videoedit}, wan2.6-i2v-flash, happyhorse-1.0-{t2v,i2v,r2v,video-edit}, kling-{v3,v2-6,v2-5-turbo}, doubao-seedance-2-0-260128, doubao-seedance-2-0-fast-260128, seedance-1-0-pro và seedance-1-0-lite. `config.example.yaml:24–39` đặt gốc OpenAI /v1, https://dashscope.aliyuncs.com/api/v1, https://ark.cn-beijing.volces.com/api/v3 và https://api-beijing.klingai.com. Danh mục tĩnh không chứng minh quyền truy cập.

**Đường gọi bổ sung, không cộng vào Standard**.

- `web/components/style_config.py:43,226,875–884` render_style_config thử TTS hoặc media (video 5 s), `web/components/digital_tts_config.py:28,182` thử TTS. Mỗi nút 1 tác vụ, có thể phát sinh A5 cho preview video. `web/components/settings.py:238` GET /system_stats kiểm tra ComfyUI, không suy luận. `api/routers/resources.py:38–148` liệt kê workflow/template, tách G0.
- `api/routers/image.py:26–58` image_generate /api/image/generate gọi media trước khi từ chối kết quả video, nên kiểm tra workflow trước submit. `api/routers/tts.py:27–93` tts_synthesize /api/tts/synthesize → audio_path, duration. Mỗi request 1 tác vụ. `api/routers/frame.py:28–69` render_frame chỉ dựng HTML.
- `W/i2v.py:264,286,307–345` ImageToVideoPipelineUI và `W/action_transfer.py:353,379,402–442` ActionTransferPipelineUI, callback generate_audio_visual_video nhận ảnh hoặc nguồn chuyển động → media API hoặc kit.execute → URL/file video. 1 job mỗi lần chạy, không gọi text trực tiếp. `W/digital_human.py:520–583,606–652,691–763,791–869` nhận nhân vật, sản phẩm, copy/tiêu đề → tùy nhánh 0–1 ảnh ghép, 0–1 TTS, 1 video. Các điểm kit.execute :652,721,763,825,869, media :583,702,798 và tts :542,634,747,853. A3/A4 và A5 là các lượt text có thể phát sinh.
- `workflows/runninghub/{analyse_image,video_understanding,digital_combination,digital_customize,digital_image,af_scail,i2v_LTX2}.json:3` và các file image_*, video_*, tts_* cùng thư mục chỉ tham chiếu ID. Không thể xác nhận số model bên trong. **Lệch tên** giữa video_understanding.json và analyse_video.json mà `W/asset_based.py:220–228,277–292`, `S/video_analysis.py:118`, `P/utils/workflow_util.py:31–57` tìm. Kiểm tra hợp đồng trước khi ánh xạ. Selfhost không đồng nghĩa offline, xem `workflows/selfhost/image_nano_banana.json:11` GeminiImageNode, `tts_edge.json:18` EdgeTTS và `image_qwen.json:76–97` encoder trong graph ảnh.
- Các khối thử độc lập dưới `D/` có thể gửi yêu cầu thật khi chạy tệp. `vlm_dashscope.py:83–119` gọi chat với ảnh và danh sách thử qwen3.6-plus, qwen3.6-flash, kimi-k2.6. `image_dashscope.py:192,218,241`, `image_gpt.py:148,179,199`, `image_seedream.py:247,268,291`, `video_dashscope.py:570,617`, `video_kling.py:407,452`, `video_seedance.py:179,224` gọi các hàm D/E trên. 0/video ứng dụng, không dùng làm probe.

## 5. Đối chiếu CLI trên Windows

**Kiểm tra thực tế không suy luận**. PowerShell Get-Command codex,agy,copilot -All, --version từng binary, codex exec --help, agy --help và --help của GitHubCopilotCLI trực tiếp. Các cờ dưới đây có trong trợ giúp cục bộ. Đối chiếu [OpenAI, Non-interactive mode](https://developers.openai.com/codex/noninteractive/), [Google, Headless mode](https://antigravity.google/docs/cli/headless/) và [GitHub, CLI command reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference). Tài liệu trực tuyến có thể khác binary. Chưa xác nhận đăng nhập hiện tại, model khả dụng, chi phí, mã lỗi cụ thể hoặc khả năng thực thi trong service account.

|Tiêu chí|Codex 0.180.0|Antigravity 1.6.6|GitHub Copilot 1.0.129|
|---|---|---|---|
|Binary tìm thấy|%LOCALAPPDATA%\Programs\OpenAI\Codex\bin\codex.exe|%LOCALAPPDATA%\agy\bin\agy.exe|Bản kiểm tra ở %LOCALAPPDATA%\GitHubCopilotCLI\copilot.exe. PATH ưu tiên <VS Code>\bin\copilot-shim\copilot.exe, còn có shim không đuôi.|
|Xác thực|Tài liệu xác nhận exec dùng lại đăng nhập. --ignore-user-config vẫn dùng CODEX_HOME cho auth. Sandbox kiểm toán báo không tìm thấy home để tạo alias.|agy login, tài liệu nêu thiếu auth trong môi trường không terminal trả lỗi. Không chạy login.|copilot login OAuth theo GitHub. Kiểm tra chính sách tổ chức và chế độ tài khoản, loại cấu hình BYOK ngoài ý muốn.|
|Không tương tác, stdin|codex exec - nhận stdin. Tránh truyền thêm prompt vì stdin sẽ được nối.|-p hoặc --print. --input-format stream-json đi với --output-format stream-json nhận NDJSON stdin, một user event/lượt, đóng stdin khi xong. Không dựa vào stdin text chưa kiểm thử.|-p/--prompt, help xác nhận piped stdin, ở --decision stdin là context. Kiểm thử stdin đơn và cách ghép -p cố định trước khi bật. --decision boolean/choice không phù hợp viết kịch bản.|
|Kết quả, log|Mặc định câu cuối stdout, tiến độ stderr theo OpenAI. --color never, --json xuất JSONL sự kiện, -o/--output-last-message ghi file. Không cần file cho text.|text, json (response trong envelope), stream-json (result cuối mỗi lượt). Tài liệu tách stdout và stderr. --log-file không đảm bảo tắt log.|--silent bỏ stats, --stream off, --no-color, --log-level none. --output-format json là JSONL, text mặc định. GitHub nêu cảnh báo policy trên stderr, chưa bảo đảm mọi log tách sạch.|
|Schema|--output-schema nhận file. Kiểm tra tập con schema và $ref của VideoScript.|--json-schema nhận chuỗi hoặc đường dẫn, stream áp dụng kết quả cuối.|Không thấy cờ JSON Schema trong help. JSONL sự kiện không ràng buộc nội dung. Yêu cầu JSON trong prompt và validate cục bộ.|
|Đầu vào đa phương thức|--image/-i đính kèm ảnh. Không thấy cờ tài liệu chung hoặc video trong exec help.|Chưa xác minh attachment ảnh/video/file cho print. File settings/schema không phải file nội dung.|--attachment lặp được cho ảnh, audio, tài liệu ở prompt mode. Vision còn tùy model và policy. Chưa xác nhận video.|
|Phiên và bối cảnh|--ephemeral, --skip-git-repo-check, -C, --no-read-memories, --ignore-user-config, --no-subagents, --web-search disabled. exec resume/fork có sẵn. Đọc cấu hình khác và chỉ dẫn toàn cục cần kiểm chứng.|--no-server chạy embedded thay cho server chung. --continue/--conversation/--resume, đa lượt NDJSON cùng tiến trình. --disable-slash-commands tắt mở rộng slash/skill ở print. Không thấy cờ ephemeral.|--no-custom-instructions, --disable-builtin-mcps, --no-ask-user, --no-auto-update, --session-id mới, --resume/--continue. Memory mặc định tắt trong prompt mode theo help. Không thấy bảo đảm không lưu lịch sử.|
|Công cụ và chỉ đọc|--sandbox read-only áp dụng lệnh shell, vẫn có thể đọc và chạy lệnh. --no-subagents có ngoại lệ feature theo help. Không xác nhận cờ tắt mọi tool.|--sandbox giới hạn terminal, --mode plan, --settings theo phiên. Google nêu auto có thể sửa file và chạy lệnh. Không suy ra plan là read-only tuyệt đối.|--available-tools, --excluded-tools, --deny-tool ưu tiên deny, --sandbox cho shell, --disallow-temp-dir. Chưa chứng minh danh sách rỗng vô hiệu mọi tool hoặc chặn hook.|
|Deadline, hủy, exit|Không thấy timeout cho exec trong help. Theo dõi turn.failed/error và turn.completed khi dùng JSONL. Chưa xác minh bảng exit code.|--print-timeout mặc định 0 chờ vô hạn. Tài liệu nêu 0 thành công, khác 0 khi lỗi, kiểm tra status/error. Tool bị từ chối mềm vẫn có thể exit 0.|Không thấy timeout tổng. --decision có thể trả nonzero khi từ chối, không suy rộng cho -p. Chưa xác minh mã lỗi chuẩn.|
|Quota và model|--model, --effort. Không xác nhận trần tài khoản hay cờ khống chế token.|--model, --effort, agy models, agy usage có trong help. Không chạy hai lệnh này.|--model, --reasoning-effort, --max-ai-credits, --usage-output-file. Không suy ra số lượt còn lại từ cached tokens.|

Cả ba cần deadline và cơ chế hủy từ host (§7). Không gắn quyền tự phê duyệt, chế độ tự động toàn quyền hoặc cờ ghi trust. Nếu không tách được xác thực tài khoản khỏi cấu hình tính phí ngoài ý muốn, không bật provider. Không suy ra phiên sạch chỉ từ thư mục tạm. Không có bằng chứng cả ba CLI chạy model cục bộ trong thử nghiệm của người dùng.

## 6. Chi phí và hiệu năng dự kiến

**Dữ liệu người dùng**. Thử prompt ngắn cho Codex báo 2.796 token, Copilot khoảng 21.700 input gồm 11.800 cached, Antigravity chưa biết. Không coi đó là hằng số khởi động, cùng loại token hay giá tiền. Không có số đo wall time, RAM hay tỷ lệ cache của video thật.

Đặt N bằng số lời kể thực tế, G=1 nếu generate, T=1 khi A1 cần gọi, M=1 nếu mẫu image/video, B=ceil(N/10), aᵢ là số lần thử B3 của lô i, R là số lần A5 thực sự gửi prompt khác rỗng. Từ §3, với Standard hoàn tất:

**L = G + T + M × Σ aᵢ + R** với i từ 1 đến B, 1 ≤ aᵢ ≤ 3. R ≤ tổng prompt_safety_retries của các job API video đủ điều kiện, mặc định tối đa 1/job. L là số lần gọi vào provider, cũng là số process nếu mỗi lần mở một CLI và không retry bên trong. Ghi log tiết kiệm N lượt tại `P/pipelines/standard.py:227` không khớp batching thực tế.

|Kịch bản 10 cảnh, không lỗi|Agent|Tác vụ khác|
|---|---:|---|
|Standard generate, chủ đề dài >15, thiếu title, image hoặc video|3|10 TTS, 10 job media, có thể thêm ảnh đầu|
|Cùng nhánh nhưng title có sẵn hoặc chủ đề ngắn|2|Như trên|
|Standard generate static, title nhập sẵn hoặc thiếu và chủ đề dài|1 hoặc 2|10 TTS, 0 media|
|Standard fixed có title, static hoặc image|0 hoặc 1|10 TTS, 0 hoặc 10 ảnh|
|Fixed thiếu title, image|2|10 TTS, 10 ảnh|
|Custom static hoặc image|1 hoặc 2|10 TTS, 0 hoặc 10 ảnh|
|AssetBased, 10 tài sản cho 10 cảnh, không animate|1|10 phân tích C1/C2, số TTS bằng tổng số câu|
|Digital Human, I2V, Action Transfer|0–1, 0, 0 mỗi tác vụ UI|Không giả định pipeline 10 cảnh cho các UI này|

Ví dụ biên, Standard generate dài chưa có title, một lô phải thử đủ ba lần và 10 clip đều viết lại một lần rồi thành công sẽ có 1+1+3+10=15 lượt text, tối đa 20 lần gửi ở vòng video ngoài. Không nhân với retry tải file. Nếu còn thêm k lần thử ở adapter, số lần mở CLI cho mỗi lượt có thể nhân (1+k). Với batch nhiều video, cộng L từng video. Rất có thể pipeline dừng sớm nếu lỗi không phục hồi.

Nếu lặp đúng số token thử thủ công 3 lần thì Codex báo 8.388, Copilot khoảng 65.100 input trong đó 35.400 cached. Đây chỉ là phép nhân minh họa, không dự đoán bill. Đo sau khi được phép bằng tổng từng lượt của input, cached thuộc input, output và reasoning khi có, thời gian queue/spawn/đến kết quả, peak RAM, tỷ lệ JSON hợp lệ và retry. Không lưu prompt. So sánh cùng model, cùng dữ liệu 1/10/11 cảnh, tách cold/warm và cấu hình tool.

**Ưu tiên tối ưu đề xuất**

1. Giữ B3 theo lô 10, không sinh prompt cho static. Cho phép title nhập sẵn. Có thể thử gộp B1+A1+B3 thành một schema sau MVP, giữ chỉ số cảnh, đo lỗi cả lô và giới hạn đầu ra trước khi dùng. Không gửi lại nội dung chủ đề dài khi chỉ cần danh sách câu. Loại ví dụ trùng và schema lặp ở CG và B0, giữ ngôn ngữ và giới hạn.
2. Mỗi job dùng thư mục trống ngoài repo. Tắt nguồn context tùy §5. Mặc định một process đang chạy trên máy, giới hạn hàng chờ và backpressure. Không lấy giới hạn RunningHub làm giới hạn CLI. Không thêm agent theo frame từ gather.
3. Cache trong bộ nhớ riêng mỗi job sau validate, cùng yêu cầu đang chạy chia sẻ một kết quả. Khóa gồm provider, bản CLI, model đã xác định, phiên bản prompt, nội dung, locale, thứ tự, schema và tùy chọn. Không cache lỗi, không dùng chéo người dùng, bỏ qua khi muốn tạo biến thể. Cache riêng mô tả asset theo nội dung và model nếu được phép.
4. Codex resume và Copilot resume mang lịch sử, không chứng minh giảm chi phí hay giữ process. Antigravity hỗ trợ nhiều lượt NDJSON trong một process theo Google, có thể thử trong **một** video, đọc result từng lượt, bộ đếm usage tích lũy, đóng stdin khi hoàn tất. Không chia sẻ phiên hay tiếp tục phiên gần nhất. So sánh với chi phí context tăng dần trước khi bật.

## 7. Kiến trúc đề xuất và điều kiện an toàn

Giữ API gọi hiện tại để Standard, Custom, AssetBased, UI và REST không phải viết lại. Kiểm tra AST bằng Python -B trên toàn bộ 117 tệp Python xác nhận **11 vị trí gọi text** (A1–A6, B1–B5, kể cả utility chưa dùng), hai vị trí chat.completions.create trong một lớp. Chọn provider ngay trong lớp này bao phủ cả A5 nếu còn instance riêng. Để job dùng cùng lựa chọn, thay việc tạo instance A5 bằng core.llm hoặc service được inject. C1/C2 và workflow đóng không đi qua điểm đó.

```mermaid
flowchart LR
 Entry[UI / REST / pipeline / A5] --> L[LLMService.__call__]
 L --> S[Snapshot cấu hình theo job]
 S --> P{Một provider}
 P --> O[OpenAICompatibleProvider gồm Ollama]
 P --> C[CodexProvider]
 P --> A[AntigravityProvider]
 P --> G[CopilotProvider]
 C --> X[CliRunner giới hạn quyền]
 A --> X
 G --> X
 X --> V[Kiểm tra kết quả]
 O --> V
 V --> T[str hoặc BaseModel]
 V --> E[Lỗi có kiểu và dừng]
```

**Chữ ký đề nghị**. Dùng typing.Protocol, dataclass bất biến và Pydantic đã có. Đây là đặc tả, không thay đổi mã.

```python
LLMService.__call__(self, prompt: str, api_key: str | None = None,
    base_url: str | None = None, model: str | None = None,
    temperature: float = 0.7, max_tokens: int = 2000,
    response_type: type[T] | None = None, **kwargs) -> str | T  # async
LLMService.bind(self, snapshot: LLMSnapshot) -> ContextManager[None]
resolve_provider(snapshot: LLMSnapshot) -> LLMProvider
LLMProvider.generate(self, request: LLMRequest) -> ProviderResult  # async
LLMProvider.probe(self) -> ProbeResult  # async
CliRunner.run(self, spec: CliSpec, stdin: bytes, *, timeout_s: float) -> CliResult  # async
ConfigManager.set_agent_config(self, provider: str, *, executable: str | None,
    model: str | None, timeout_s: int) -> None
```

- Snapshot chốt ngay khi nhận request/job, dùng ContextVar có reset trong finally và truyền rõ qua ranh giới thread/loop. Không ghi provider lên singleton dùng chung. Khi không có bind, chốt cho một lời gọi trực tiếp. Không để đổi cấu hình giữa các cảnh chuyển Agent sang API. `P/service.py:84,115` giữ bản dict trong khi A0 đọc động. `P/pipelines/asset_based.py:121,201` lưu trạng thái từng job trên instance, cần instance riêng khi chạy đồng thời.
- LLMRequest chỉ mang prompt, model, temperature, max_tokens, schema tùy chọn và loại tác vụ. Thông tin API riêng chỉ đi tới OpenAICompatibleProvider. ProviderResult chứa text cuối, usage tùy chọn và mã kết thúc. CliSpec do adapter tạo từ executable đã kiểm tra, args cố định, cwd, môi trường tối thiểu. CliResult chứa exit code và output giới hạn dung lượng. ProbeResult tách installed, version, capabilities, auth unknown và lý do chưa sẵn sàng.
- Giữ nguyên hành vi API/Ollama, kwargs API và parser tương thích. Agent từ chối api_key/base_url override, model sai và kwargs lạ. Không dùng gpt-3.5-turbo, dummy-key hay dữ liệu preset cho Agent. Không có cờ tương đương chính xác temperature/max_tokens được xác minh. Công bố best effort với giới hạn trong prompt và giới hạn byte riêng, trả UnsupportedCapability nếu bắt buộc điều khiển chính xác. Không cắt cụt JSON.
- Dùng response_type cho B5. B1–B4 có thể giữ chuỗi JSON ở MVP và kiểm tra chặt sau parse. Sau đó truyền schema nội bộ cho list, trả đúng kiểu caller đang dùng, chỉ chèn schema một lần nếu CLI không hỗ trợ native. Kiểm tra min/max, trường bắt buộc, danh sách thật, số phần tử, index không trùng, duration dương và tài sản đã cho phép. Với Agent, tách envelope đúng phiên bản, nhận duy nhất kết quả cuối, loại sự kiện progress, từ chối output rỗng, nhiều kết quả mâu thuẫn, JSON hỏng hay log lẫn text không phân loại được. Không lấy bừa dòng cuối hoặc khối ngoặc đầu tiên.
- Không có fallback giữa provider. Unknown provider, cấu hình hỏng, binary mất, quota, auth, policy, modality không hỗ trợ đều dừng minh bạch. Với Agent, A5 không tự chuyển API hay tự sửa rồi gửi lại khi không được phép. Nếu cần C/D/E/F/G phải chọn rõ và hiển thị nhà cung cấp, dữ liệu gửi, khả năng tính phí trước submit. Chế độ chỉ Agent cho text phải chặn workflow sinh copy bên ngoài như :825 nếu không có copy người dùng hoặc nhánh tách riêng.

### Biện pháp bắt buộc trước khi bật

1. **Ranh giới tiến trình**. Chỉ dùng đường dẫn .exe tuyệt đối đã xác minh, đúng nhà cung cấp, thư mục cài tin cậy và phiên bản cho phép. Kiểm tra lại khi thay binary, loại .bat/.cmd/.ps1, alias, shim chưa duyệt, thư mục repo, đường mạng và reparse point ngoài phạm vi. Không lấy executable, args, cwd hay env từ request hoặc LLM. Dùng argv tách biệt qua create_subprocess_exec hoặc launcher Win32 tương đương, không shell=True, không cmd hay PowerShell. stdin bytes UTF-8, EOF rõ, không đưa prompt vào argv, không nối lệnh. Kiểm tra Unicode, ký tự điều khiển, NUL, prompt quá lớn và ký hiệu slash. Schema file do host tạo, ACL giới hạn, chỉ đọc cho Agent.
2. **Quyền tối thiểu**. Thư mục làm việc ngẫu nhiên ngoài checkout và ngoài cây có AGENTS.md, không mount mã nguồn, output hay home đầy đủ. Tài khoản thực thi ít quyền hoặc môi trường cô lập có ACL từ chối đọc/ghi dự án, chỉ cấp thư mục tạm và quyền đăng nhập chính thức cần thiết. Chặn shell, sửa file, MCP, extensions, hook, subagent, duyệt web và công cụ mạng, hạn chế egress đến dịch vụ bắt buộc. Chính sách OS giới hạn tiến trình con theo danh sách kiểm chứng từng binary. Job Object chỉ quản lý vòng đời. **Nếu không chứng minh được chặn lệnh tùy ý và ghi mã nguồn thì vô hiệu adapter**. Cwd, prompt dặn không dùng tool, --sandbox hoặc kiểm tra log sau sự kiện riêng lẻ đều không đủ.
3. **Bí mật và dữ liệu**. Không sao chép token, không đọc credential store, không tự login, không vượt hạn mức. Dùng phiên đăng nhập chính thức trong đúng tài khoản chạy. Môi trường allowlist tối thiểu cho Windows, TLS, temp và auth cần thiết. Không mặc nhiên kế thừa key API, token Git, proxy có mật khẩu hoặc thiết lập provider dự phòng. Đánh giá log và lưu phiên do chính CLI tạo. Chỉ log ID job, provider, thời gian, kích thước, loại lỗi và usage tổng. Bỏ nội dung tại `api/routers/llm.py:43,58–59`, `api/routers/video.py:108`, CG:91,117,132, `S/llm_service.py:172,207,330`, `S/api_media.py:627–630`, `D/vlm_client.py:38–55`. Không trả stderr, traceback, URL có bí mật hay raw exception cho client.
4. **Prompt injection**. Đóng gói text, OCR, metadata và mô tả VLM như dữ liệu không tin cậy. Chỉ gửi ID tài sản, không yêu cầu Agent mở file. Không thực thi nội dung trả về. Escape theo ngữ cảnh HTML và lọc URL/template_params, tránh ghi đè title/text/image vì `S/frame_html.py:291–308,417–426` thay chuỗi trực tiếp và merge ext. Hạn chế request của Chromium, dùng template tin cậy. Xác thực đường dẫn trong thư mục tài sản được cấp phép trước dùng.
5. **Windows và hủy**. Deadline bao gồm chờ, spawn, ghi, đọc và wait. Đọc hai pipe đồng thời với giới hạn, ví dụ 1 MiB stdout và 64 KiB stderr, dừng khi tràn. Đề nghị 120 s/lượt làm mốc thử. Gắn process vào [Windows Job Object](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects) với KILL_ON_JOB_CLOSE trước khi cho chạy, không breakaway, handle không kế thừa. Cần launcher tạo suspended rồi assign và resume hoặc cơ chế gắn nguyên tử tương đương. Không giả định asyncio tự làm việc này. Với timeout, CancelledError, đóng app hoặc hủy task, đóng stdin, chờ ngắn, terminate job, drain có hạn, reap, xóa file tạm, nhả slot trong finally, phát lại cancellation. Không diệt theo tên, không dùng server chung ngoài cây. Kiểm tra nested job và Proactor (`web/utils/async_helpers.py:33–40`). Hủy cục bộ không bảo đảm hủy tính phí từ xa.
6. **Hạn mức**. Một slot cho máy, đồng bộ liên tiến trình nếu REST và Streamlit cùng chạy, giới hạn hàng chờ. Không dùng một asyncio.Semaphore toàn cục qua nhiều loop. Mặc định không retry CLI. Một ngân sách chung cho từng thao tác, tối đa thêm một lần có backoff và jitter khi lỗi tạm thời chắc chắn chưa gửi hoặc sửa định dạng được phép. Không lặp khi quota, auth, từ chối, timeout không rõ trạng thái, cancel hoặc thiếu CLI. Chặn retry lồng CG:308,362,412,454 và A5. Dừng khi vượt hạn mức, hiển thị thời điểm thử lại nếu có, không đổi tài khoản.

## 8. WebUI, cấu hình và REST

|Hiện trạng có nguồn|Thay đổi đề xuất|
|---|---|
|`P/config/schema.py:22–26,126–143` LLMConfig chỉ có api_key/base_url/model. validate_required chỉ dựa is_llm_configured. `P/config/manager.py:33–50,71–127` singleton đọc, deep merge, validate, get/set_llm_config.|Thêm llm.provider enum api, codex, antigravity, copilot. YAML cũ thiếu trường → api, Ollama giữ preset API. Agent dùng llm.agent.executable tùy chọn qua discovery, llm.agent.model tùy chọn, llm.agent.timeout_s có biên. Không đòi key, base_url hay model API. Tách kiểm tra schema, binary và auth. Không tự chuyển sang API nếu provider sai.|
|`config.example.yaml:9–18`, `P/config/loader.py:33–47,58–64` safe_load, lỗi đọc trả dict rỗng, lưu YAML UTF-8.|Bổ sung mẫu không bí mật. Phân biệt mất/hỏng file với YAML cũ hợp lệ. Chặn chạy khi không xác định cấu hình. Lưu nguyên phần api_providers, comfyui và preset cũ, không copy key sang agent. Ghi nguyên tử, không ghi đè khi probe lỗi. Không lưu phiên đăng nhập.|
|`web/components/settings.py:24–105,110–203,437–443,484–496` preset, ba trường bắt buộc, session_state.llm_loaded_models, hai chỗ kiểm tra trước set và save, có reset.|Chọn provider trước preset. API giữ Load/Test. Agent ẩn ba trường API, chọn binary từ danh sách cài đặt được duyệt, hiển thị đường dẫn, phiên bản, model mặc định CLI hoặc tên đã kiểm tra, timeout. Xóa cache danh sách cũ khi đổi provider/URL. Thay cả hai điều kiện lưu, reset có cảnh báo, không tự kích hoạt API từ session cũ.|
|G0 và `S/api_asset_analysis.py:63–85` là hai loại danh sách khác nhau.|Nút kiểm tra Agent chỉ chạy --version và help với timeout, không suy luận, báo rõ chưa xác nhận đăng nhập/quota. Không gọi /models, không tự gọi agy models/usage. Test live chỉ khi chủ động chọn và hiểu chi phí. Giữ VLM riêng.|
|`web/components/output_preview.py:70,76,238`, `W/asset_based.py:481,503`, `digital_human.py:430,499`, `i2v.py:220,254`, `action_transfer.py:296,343` đều gọi validate chung.|Đổi validate tập trung là đủ để nhận Agent. Sau đó chỉ yêu cầu LLM khi nhánh cần A/B, preflight TTS, VLM, media riêng. Nếu tắt text, tắt luôn A5. Gắn hủy và thông báo lỗi có kiểu cho đơn, batch và UI chuyên biệt.|
|`web/i18n/locales/en_US.json:147,181–202,270` và `web/i18n/locales/zh_CN.json:147,181–202,270`|Cập nhật status.llm_config_incomplete, settings.not_configured, settings.llm.*, wizard.llm_required và thông báo provider, executable, probe, auth, quota, timeout, hủy, tính phí, capability trong cả hai locale.|
|`P/pipelines/standard.py:501–502`, `custom.py:447–448`, `asset_based.py:918–919`, `web/utils/history_persistence.py:77–78` lấy model/base_url từ core.config.|Ghi provider/model hiệu lực từ snapshot, bỏ URL khi dùng Agent, không lưu đường dẫn CLI hay nội dung chẩn đoán. Đọc được lịch sử cũ.|
|`api/config.py:25–31,42`, `api/app.py:112–135` host 0.0.0.0, CORS rộng. `api/dependencies.py:30–52` core dùng chung.|Provider do quản trị viên cấu hình trên server, giữ request schema. Áp dụng khi khởi động hoặc reload có kiểm soát, không giả định process REST thấy ngay thay đổi WebUI. Agent mặc định chỉ loopback và kiểm tra quyền truy cập, giới hạn origin, rate, kích thước body, xác thực trước khi cho phép truy cập từ xa. CORS không thay thế xác thực. Không cho client chọn đường dẫn, flags, bật tool, thay provider hay gửi key. Trả mã lỗi ổn định, ví dụ 422 capability, 429 quota, 503 unavailable/auth upstream, 504 timeout, task async lưu lỗi đã lọc.|

**Biến môi trường**. A0 đọc config_manager, không thấy biến riêng chọn Agent. `D/config.py:22–49` ưu tiên env khác rỗng trong Config cho OPENAI_*, DASHSCOPE_*, ARK_*, KLING_*, LOCAL_PROXY, PRINT_MODEL_INPUT và các khóa DeepSeek/Gemini. Client còn có thể nhận tham số explicit trước khi tra Config. `S/comfy_base_service.py:259–278` dùng COMFYUI_BASE_URL, RUNNINGHUB_API_KEY, RUNNINGHUB_INSTANCE_TYPE. Không đổi ý nghĩa các biến này. MVP không cần env mới. Nếu cần deploy headless sau này, chỉ cho phép PIXELLE_LLM_PROVIDER và PIXELLE_AGENT_EXE từ môi trường quản trị, xác thực như YAML, hiện nguồn override, không cho env âm thầm đổi Agent sang API. Tránh kế thừa proxy biến đổi tạm thời tại `D/video_dashscope.py:51–68`.

## 9. Kế hoạch kiểm thử và triển khai

### Kiểm thử offline đề xuất

Dùng unittest.IsolatedAsyncioTestCase, unittest.mock, fake transport và tiến trình giả chỉ nhận dữ liệu thử. Không dùng CLI thật trong CI. Chặn socket ngoài loopback, patch AsyncOpenAI, OpenAI, HTTPX, requests, DashScope và ComfyKit để fail khi đi nhầm nhánh. Mỗi trường hợp kiểm tra cả số lần gọi và không lộ bí mật.

|Tệp test mới|Ca kiểm thử và tiêu chí|
|---|---|
|`tests/test_llm_providers.py`|Ba adapter trả text, JSON, JSONL có progress và stderr hợp lệ. Tách đúng final, nhận lỗi nonzero, soft denial exit 0, quota, auth, thiếu binary, phiên bản sai, rỗng, UTF-8 lỗi, log lẫn stdout, hai final, từ chối attachment chưa hỗ trợ trước spawn.|
|`tests/test_cli_runner.py`, `tests/fixtures/fake_agent.py`|Giả stdin tiếng Việt, Trung, emoji, CRLF, dấu nháy, ký tự shell, prompt dài và injection. Kiểm tra argv không có nội dung, cwd ngoài repo, env tối thiểu. Giả treo, flood hai pipe, tạo process con vô hại, timeout/cancel giữa stream, queue đầy, cleanup, không sót child, không sửa file đánh dấu. Launcher giả chỉ được inject trong test.|
|`tests/test_llm_contracts.py`|Bao phủ A1–A6, B1–B5, JSON sai key/type, thừa thiếu cảnh, fence, duration âm, trùng scene, asset ngoài danh sách, 1/10/11/20 cảnh, retry đúng ngân sách, không retry auth/quota. Kiểm tra title mốc 15/16, fixed và template video dùng B3.|
|`tests/test_provider_config.py`|YAML cũ, Ollama, API có override, chuẩn hóa URL, listing 401/timeout, Agent thiếu toàn bộ key/base_url, probe không mạng, đổi provider giữa job, hai loop, hai process, reset, config hỏng và round trip không mất cấu hình media.|
|`tests/test_agent_routes.py`|R1–R5 sync/async, DELETE, batch, Digital Human, preview, A5 khi video bị từ chối, lỗi trả đã lọc. Đặt key API giả có sẵn và vẫn assert 0 constructor/GET/POST API text trong Agent kể cả khi lỗi, model không hỗ trợ hay mid-job reload. Kiểm tra media chỉ chạy theo lựa chọn.|
|`tests/test_agent_video.py`|E2E offline dùng fake Agent, audio fixture tự tạo, background cục bộ, Chromium và FFmpeg thật. Standard 10 cảnh static có title → đúng 1 request, fixed có title → 0. ffprobe xác nhận MP4 có video và audio, duration hợp lý, đúng thứ tự, metadata/storyboard, không gọi media. Thử thêm ảnh/video người dùng với C giả và animation tắt.|

**Live tách biệt**. `tests/live/test_agent_smoke.py` chỉ chạy khi chủ tài khoản bật rõ từng provider và ngân sách. Thử text ngắn, schema hợp lệ, stdin đa ngôn ngữ, policy công cụ, phát hiện log, quota qua thông báo sẵn có, hủy và một video ngắn. Đo latency/token khi có. Không cố làm cạn quota. Kiểm thử quyền bằng fixture vô hại trong môi trường riêng trước khi nhận dữ liệu thật. Đăng nhập thủ công bằng cơ chế chính thức. Không chạy live trong lần kiểm toán này.

### Thứ tự và danh sách file chính xác

Danh sách dưới đây là kế hoạch tương lai. Tệp duy nhất tạo trong kiểm toán là báo cáo này.

1. **Đóng băng hợp đồng**. Tạo các tệp test ở bảng trên theo từng giai đoạn. Tạo `pixelle_video/services/llm_providers/__init__.py`, `base.py`, `openai_compatible.py` trong cùng thư mục. Đặt types và Protocol trong base.py, factory trong __init__.py. Sửa `pixelle_video/services/llm_service.py`, `pixelle_video/config/schema.py`, `pixelle_video/config/manager.py`, `pixelle_video/config/loader.py`, `config.example.yaml`. Không cần sửa llm_presets.py hay llm_util.py nếu giữ nguyên API. Nghiệm thu API và Ollama như cũ, YAML cũ không cần migrate.
2. **Codex và cô lập**. Tạo `pixelle_video/services/llm_providers/cli_runner.py`, `windows_job.py`, `codex.py` trong cùng thư mục. Sửa `pixelle_video/service.py` để bind chính sách và dọn runner, `pixelle_video/services/api_media.py` cho A5, `pixelle_video/utils/content_generators.py` cho validate/retry. Sửa `pixelle_video/services/frame_html.py` bảo vệ render. Nghiệm thu với fake CLI, Windows Job và chính sách không công cụ. Không bật khi chưa xác minh giới hạn OS.
3. **WebUI và video đầu**. Sửa `web/components/settings.py`, `web/components/output_preview.py`, `web/state/session.py`, `web/utils/batch_manager.py`, `web/i18n/locales/en_US.json`, `web/i18n/locales/zh_CN.json`. Hiển thị đúng provider, lưu và mở lại khi ba trường API trống, probe không mạng, chạy ca static §10. Không cần đổi thuật toán Standard để tạo video đầu.
4. **Phủ các biên còn lại trước phát hành**. Sửa `web/pipelines/digital_human.py`, `web/pipelines/asset_based.py`, `web/pipelines/i2v.py`, `web/pipelines/action_transfer.py`, `web/components/style_config.py` cho scope, quyền và preview. Sửa `pixelle_video/pipelines/standard.py`, `pixelle_video/pipelines/custom.py`, `pixelle_video/pipelines/asset_based.py`, `web/utils/history_persistence.py` cho snapshot, prefix, log và asset ID. Nếu dùng ID, chỉnh cả `pixelle_video/prompts/asset_script_generation.py`. Sửa `api/config.py`, `api/app.py`, `api/dependencies.py`, `api/routers/llm.py`, `api/routers/content.py`, `api/routers/video.py`, `api/routers/image.py`, `api/tasks/manager.py` cho giới hạn, lỗi, bind và hủy. Nghiệm thu toàn bộ 11 điểm text, không đổi provider khi lỗi hoặc đổi cấu hình giữa job.
5. **Mở rộng từng CLI**. Tạo `pixelle_video/services/llm_providers/antigravity.py` rồi `pixelle_video/services/llm_providers/copilot.py`, đăng ký trong __init__.py và bật theo capability đã kiểm thử. Antigravity có schema và khả năng dùng lại process, cần khóa quyền auto. Copilot cần xác nhận stdin, grammar JSONL, chi phí context và binary. Không thêm framework. `pyproject.toml:13–29` đã có Pydantic, OpenAI, Edge TTS, ComfyKit và Playwright. Dự kiến dùng stdlib cho orchestration, cân nhắc binding Win32 đã kiểm chứng nếu không thể bảo đảm launcher an toàn. Không có lý do đổi lockfile ở bước kiểm toán.

**Rủi ro và chặn phát hành**. Mức nghiêm trọng cao nhất là chạy công cụ tùy ý từ REST, lộ thông tin qua context/log, âm thầm chọn API và bỏ sót process con. Phải kiểm tra thực quyền, tài khoản, policy, egress, abort và zero API trước release. Rủi ro cao tiếp theo là schema CLI khác phiên bản, ghi đè cấu hình giữa job và chi phí retry media. Rủi ro vận hành là quota, giọng đọc, khả năng Chromium khởi chạy, font, mạng và RAM. Chưa xác minh bằng suy luận thật, chưa có benchmark hoặc MP4 nghiệm thu. Chưa xác nhận nội bộ RunningHub, model được cấp cho từng tài khoản hay quyền dùng tự động theo gói. Không mặc định hỗ trợ vision/video nếu chỉ có attachment.

## 10. Phán quyết và video đầu tiên

|Câu hỏi|Kết luận|
|---|---|
|Bỏ khóa LLM thương mại được không?|Có. Ollama đã có preset §3. Standard fixed với title và static không cần suy luận text nhưng WebUI hiện vẫn chặn nếu thiếu cấu hình §8. Agent cần adapter và xác thực tài khoản riêng, không cần key giả.|
|Toàn bộ text qua Agent được không?|Có cho 11 vị trí Python đã xác định, kể cả JSON và A5 nếu giữ đúng hợp đồng. Không thể bảo đảm thay model bên trong workflow trả texts[0]. Muốn toàn bộ copy qua Agent phải tách bước đó hoặc chặn workflow đóng.|
|Phần nào giữ provider?|Cần giữ TTS, sinh ảnh/video, workflow chuyên biệt, VLM ảnh/video cho đến khi kiểm chứng adapter phù hợp. Render và FFmpeg chạy ngoài Agent (§2, §4).|
|Máy hiện tại làm video hoàn chỉnh được không?|Có cơ sở kỹ thuật cho video mẫu tĩnh hoặc dùng media sẵn. Theo người dùng, Windows 11, Python 3.14.5, uv 0.14.0, FFmpeg 9.1, i7-13620H, RAM 16 GB, Intel UHD, không NVIDIA. Kiểm tra trực tiếp thấy ffmpeg, ffprobe, encoder libx264 và aac, thư mục Chromium và headless shell 1208 trong cache Playwright. `S/video.py:586,658` dùng libx264. Chưa chạy render, không cam kết tốc độ, không chọn diffusion, video model hay VLM 8B cục bộ làm điều kiện MVP.|
|Còn cần dịch vụ ngoài nào?|Đường Agent dùng tài khoản và kết nối dịch vụ tương ứng, Edge TTS cần mạng. Mẫu static_default có nền CDN tại `templates/1080x1920/static_default.html:238`, dùng background cục bộ để loại phụ thuộc này. Không cần API ảnh/video hoặc ComfyUI cho đường static. Muốn offline hoàn toàn phải giải quyết cả model, TTS và tài nguyên template.|
|Media sẵn có bỏ API tạo ảnh/video được không?|Có, AssetBased gắn file trực tiếp nếu không bật api_video_workflow. Vẫn còn phân tích C, B5 và TTS. Có thể thêm chế độ nhập mô tả thủ công theo ID để bỏ VLM sau MVP, hoặc dùng nền tĩnh cục bộ. Không coi fallback phân tích lỗi là chế độ bỏ VLM.|
|Agent đầu tiên?|Codex vì stdin rõ ràng, schema file, final stdout tách stderr, ephemeral và khả năng chạy ngoài repo với thư mục làm việc riêng. Số token ban đầu thuận lợi nhưng khác thước đo. Ưu tiên này phụ thuộc kiểm chứng chặn shell và auth trong môi trường cô lập.|
|MVP tối thiểu?|Provider Codex cho text/JSON, runner an toàn, cấu hình không key, chặn fallback, B1 đã validate, UI chọn provider và một ca E2E. Dùng Standard mode=generate, n_scenes=10, title nhập sẵn, frame_template=1080x1920/static_default.html, tts_inference_mode=local với giọng phù hợp, nền cục bộ, không BGM và không workflow media. Xem `web/components/style_config.py:356,382–386`, `P/pipelines/standard.py:235–274`, `S/frame_processor.py:166–188`. Kiểm tra riêng giọng theo ngôn ngữ vì mặc định zh-CN-YunjianNeural. Mục tiêu 1 lượt Agent, 10 đoạn có tiếng, MP4 phát được và 0 request LLM API. Đối chứng fixed có title để tách lỗi dựng khỏi lỗi Agent.|

**Trạng thái**. Kiểm toán tĩnh đã hoàn tất. Các giao diện, thay đổi và test nói trên là đề xuất. Không có thay đổi ứng dụng, cấu hình, dependency, lockfile, commit hay push.
