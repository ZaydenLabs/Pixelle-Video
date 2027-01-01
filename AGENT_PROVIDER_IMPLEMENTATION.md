# Tích hợp Codex CLI trong Pixelle-Video

Ngày 31/12/2026 · nhánh `feature/agent-provider` · nền `848b054e4fae40dabc62ec58e960b573e83793ac`

## Kết quả

**Đã tạo và kiểm tra [The AI Revolution](output/20261231_075347_3638/final.mp4)** bằng Standard ở chế độ generate với Codex CLI 0.180.0, Edge TTS 7.4.3, Chromium và FFmpeg. Không dùng LLM API key, Ollama, ComfyUI, RunningHub, API tạo ảnh/video hoặc GPU NVIDIA. Cần mạng cho tài khoản ChatGPT và giọng đọc Edge. Các tệp output nằm cục bộ, Git bỏ qua chúng.

|Lần chạy|MP4|Kết quả thực tế|
|---|---|---|
|Offline với phản hồi giả và âm thử, không phải video live|[output/20261231_074642_5024/final.mp4](output/20261231_074642_5024/final.mp4)|10 cảnh, 4,023 s, 0 lượt Codex thật|
|Đối chứng fixed, Edge TTS thật|[output/20261231_074958_f9fe/final.mp4](output/20261231_074958_f9fe/final.mp4)|1 cảnh, 3,48 s, 0 LLM|
|Đối chứng fixed dài, kịch bản tiếng Anh viết sẵn, Edge TTS thật|[output/20261231_075145_4a0b/final.mp4](output/20261231_075145_4a0b/final.mp4)|10 cảnh, 54,38 s, 0 LLM|
|Generate, lời kể Codex thật|[output/20261231_075347_3638/final.mp4](output/20261231_075347_3638/final.mp4)|10 cảnh, 56,202669 s, 2.270.380 byte, 1 lượt cho video thành công|

**Tổng cộng đã gửi 2 lượt suy luận Codex trong quá trình triển khai**. Lượt đầu thoát với mã 0 nhưng parser từ chối một item ngoài danh sách trước khi lưu kết quả. Không có số token hoặc bản ghi đủ để khẳng định loại item của lượt đầu. Sau khi người dùng cho phép thêm đúng một lượt, đã sửa parser và kiểm thử offline rồi chạy lượt thứ hai. Lượt này có item.completed loại error không kết thúc turn, tiếp theo là agent_message, turn.completed thành công và câu trả lời trùng tệp cuối. Theo usage của lượt thành công có 9.035 input, 0 cached, 0 cache write, 174 output, 0 reasoning output. Không suy đoán chi phí hay tổng token hai lượt. Probe phiên bản, feature và trạng thái đăng nhập không gửi prompt.

**Kiểm tra media thật**. Đọc lại 10 câu tiếng Anh trong `output/agent-verification.json`, có một số dấu câu toàn chiều rộng theo đầu ra model. Storyboard ghi đúng title, 10 frame, voice en-US-GuyNeural, tốc độ 1.0, template static_default, media_workflow null và không có prompt ảnh. ffprobe xác nhận H.264 1080×1920, 1.684 frame hình, AAC 24 kHz. FFmpeg giải mã toàn bộ với -xerror, timestamp DTS tăng dần ở cả hai stream gốc. Mẫu giữa từng cảnh trong MP4 gần nhất với đúng ảnh PNG tương ứng trong 10 ảnh tham chiếu, sai số xám trung bình 0,39–0,40 trên thang 255. RMS từng đoạn tiếng từ −21,0 đến −19,5 dBFS. Đây là kiểm tra tín hiệu và nội dung văn bản, chưa chấm phát âm bằng người nghe. Khi trích PCM thử ở 16 kHz, FFmpeg cảnh báo timestamp làm tròn trùng, phép đo cuối giữ nguyên 24 kHz. Script chặn AsyncOpenAI, media và ComfyKit, bộ đếm provider chỉ ghi Codex. Không có request API text thương mại hay media do Pixelle phát sinh trong đường chạy này. Không đo lưu lượng nội bộ dịch vụ ChatGPT.

## Chạy trên Windows

Từ PowerShell với môi trường dự án đã cài, dùng lệnh sau.

```powershell
# Chạy từ thư mục gốc của Pixelle-Video
uv run --no-sync python -m streamlit run web/app.py --server.address 127.0.0.1 --server.port 8501
```

Mở [WebUI](http://127.0.0.1:8501). Trên máy khác cần đồng bộ dependency theo uv.lock và có Chromium của Playwright trước khi chạy --no-sync. Máy đã kiểm tra có sẵn Chromium. Nếu cần đăng nhập, dùng cơ chế `codex login` của OpenAI và chọn ChatGPT. Không đưa token vào Pixelle.

1. Trong System Configuration chọn **LLM provider → Codex CLI**. Để trống model để dùng mặc định, timeout 120 s mặc định, 10–900 s hợp lệ. Chạy **Test Codex connection** để kiểm tra bản CLI, giới hạn công cụ và trạng thái ChatGPT. Nút không kiểm tra quota hoặc gửi suy luận. Nhấn Save trước khi tạo video. WebUI vẫn giữ các tùy chọn API media độc lập.
2. Ở Standard, chọn generate, nhập chủ đề **How Artificial Intelligence Is Changing Our World**, title **The AI Revolution** và 10 cảnh. Chọn mẫu tĩnh `1080x1920/static_default.html`, giữ nền mặc định `static_sky.svg`, Edge TTS local, en-US-GuyNeural, 1.0×, tắt BGM. Không chọn workflow media. Title có sẵn tránh một lượt text.
3. Để quay lại dịch vụ cũ, chọn OpenAI Compatible API, preset hoặc Custom, nhập các trường của API rồi lưu. Ollama vẫn là preset của provider api. Khởi động lại process REST riêng để đọc cấu hình đã lưu. Không cho phép cấu hình Agent từ payload REST.

Mẫu phần YAML trong `config.yaml` nếu cấu hình trực tiếp, không cần thêm ba trường API.

```yaml
llm:
  provider: codex
  agent_model: ""
  timeout_s: 120
```

Không tạo hay sửa config cá nhân khi chạy test. Schema mặc định api để giữ tương thích YAML cũ. Chuyển provider giữ các trường API đã lưu, Codex không dùng chúng. Không có khóa giả cho Codex. Lỗi YAML dừng tải, lưu thay tệp nguyên tử. Không sửa cài đặt Codex toàn cục.

## Mã đã triển khai

- `LLMService.__call__` giữ giao diện text và response_type Pydantic. Snapshot bằng ContextVar khi vào job, WebUI và dependency REST, kế thừa qua asyncio task. Mỗi request chọn đúng một adapter trước khi tạo client. Có capabilities, probe, request metadata, bộ đếm theo instance, thời gian, trạng thái và usage nếu có. Không log nội dung từ transport. API tương thích dùng AsyncOpenAI và hỗ trợ Ollama. Codex không tạo client này, không gọi GET /models, không tự chuyển provider.
- Codex dùng stdin UTF-8, argv riêng, cwd tạm ngoài Git, --ephemeral, --ignore-user-config, --no-read-memories, --no-subagents, --web-search disabled, --sandbox read-only, --json và --output-last-message. Schema tệp riêng cho B1–B5. Parser phân biệt thông báo tiến độ, item lỗi không nghiêm trọng và lỗi kết thúc theo [định nghĩa JSONL của Codex](https://github.com/openai/codex/blob/main/codex-rs/exec/src/exec_events.rs). Không dùng stderr làm câu trả lời. Từ chối kết quả trống, mơ hồ, tool, trường sai kiểu, JSON lỗi, sai số cảnh và asset ID không hợp lệ.
- Đường dẫn Windows giới hạn ở bản OpenAI trong LocalAppData và đích junction standalone 0.180.0 đã xác minh. Windows Job Object tạo process suspended rồi gắn job trước khi resume, giới hạn một process đang sống trong job và kill-on-close. Khóa tệp trong TEMP giới hạn một CLI cùng lúc cho các process dùng chung thư mục tạm. Đọc hai pipe riêng có giới hạn, timeout và hủy dừng tiến trình. Không dùng shell=True. Tắt các feature shell_tool, view_image, hooks, plugins, apps, computer_use, browser_use, image_generation, code_mode, multi_agent_v2 và nguồn context bổ sung. Không dựa riêng vào read-only. Kiểm tra phiên bản và tính năng không đạt sẽ dừng.
- Streamlit yêu cầu bind loopback khi dùng Codex. REST từ chối client hoặc hostname ngoài loopback, Origin và một số header chuyển tiếp trong Agent mode. Chỉ dùng trên máy cá nhân tin cậy, không đặt sau reverse proxy công khai. REST chat trả 422 khi client yêu cầu kiểm soát temperature hoặc max_tokens trên Codex. Các tham số này của caller pipeline cũ không được thực thi chính xác bởi CLI. Không truyền đối số tùy ý hoặc tệp đa phương thức. Lỗi quota, auth, timeout, định dạng và capability có kiểu riêng. Không thử lại inference Agent tự động.
- Bảo vệ title/text bằng HTML escaping, không để ext ghi đè nội dung hệ thống. Chỉ dùng template tin cậy. Nền SVG mới nằm cạnh HTML, bỏ CDN của mẫu thử. Không thay engine dựng. TTS, VLM, API media và workflow bên ngoài giữ đường dịch vụ riêng.

### Đối chiếu 11 vị trí theo báo cáo kiểm toán

|ID|Đường gọi sau tích hợp|Mức kiểm tra|
|---|---|---|
|A1|content_generators.generate_title → llm|Mock thành công, video thật bỏ qua nhờ nhập title|
|A2|CustomPipeline._custom_prompt_generation|Mock gọi trực tiếp utility|
|A3|Digital Human nhánh API video → _promotion_copy|Mock helper chung, không chạy media trả phí|
|A4|Digital Human nhánh API ảnh → _promotion_copy|Mock helper chung, không chạy media trả phí|
|A5|APIProviderMediaService._neutralize_video_prompt dùng core.llm, nếu không có core vẫn dùng facade|Mock thành công và lỗi, không fallback khi Agent lỗi, mặc định tắt retry video có phí trong Codex|
|A6|REST llm_chat → core.llm|Mock text, quota và 422, kiểm tra chặn client xa|
|B1|generate_narrations_from_topic|Mock và live đủ 10 câu trong một lần|
|B2|generate_narrations_from_content|Mock utility JSON|
|B3|generate_image_prompts|Mock 11 câu thành lô 10+1|
|B4|generate_video_prompts|Mock lô 10+1 và lỗi không retry|
|B5|AssetBasedPipeline.generate_content → VideoScript|Mock ID ánh xạ nội bộ, kiểm tra trùng thứ tự, ID lạ, thời lượng và câu trống|

### Tệp tạo và sửa

**Tạo mới** trong `pixelle_video/services/llm_providers/` gồm `__init__.py`, `base.py`, `openai_compatible.py`, `cli_runner.py`, `windows_job.py`, `codex.py`. Thêm `templates/1080x1920/static_sky.svg`, `tests/__init__.py`, `tests/test_agent_provider.py`, `tests/test_agent_ui.py`, `tests/verify_agent_video.py`, `tests/check_agent_media.py` và báo cáo này.

**Sửa** theo thư mục, các tên trong mỗi dòng đều thuộc thư mục ghi ở đầu dòng.

- `.gitignore` cho phép Git nhận diện hai module unittest bị quy tắc test_*.py loại trừ.
- Gốc gồm `config.example.yaml`, `pyproject.toml`, `uv.lock`. Chỉ nâng edge-tts 7.2.7 → 7.4.3 vì WebSocket HTTP 403 tái hiện được với bản cũ. Cùng câu và giọng thử ở 7.4.3 nhận 20.880 byte audio trước khi cập nhật .venv. Xem [phát hành upstream](https://github.com/rany2/edge-tts/releases). Không cài package toàn hệ thống.
- `pixelle_video/` gồm `service.py`, `config/{loader,manager,schema}.py`, `pipelines/{asset_based,custom,standard}.py`, `prompts/asset_script_generation.py`, `services/{api_media,frame_html,llm_service}.py`, `utils/{content_generators,tts_util}.py`.
- `api/` gồm `dependencies.py`, `routers/{content,image,llm,tts,video}.py`. Tại image và tts chỉ bỏ log đầu vào.
- `web/` gồm `components/{output_preview,settings}.py`, `i18n/locales/{en_US,zh_CN}.json`, `pages/1_🎬_Home.py`, `pipelines/{action_transfer,digital_human,i2v}.py`, `utils/{batch_manager,history_persistence}.py`.
- `templates/1080x1920/static_default.html`. Giữ nguyên `AGENT_PROVIDER_AUDIT.md`, đã đối chiếu SHA-256 trước và sau.

## Kiểm thử thực tế

```powershell
uv run --no-sync python -B -m unittest discover -s tests
uv run --no-sync python -B -m tests.verify_agent_video offline
uv run --no-sync python -B -m tests.verify_agent_video control
uv run --no-sync python -B -m tests.verify_agent_video fixed
uv run --no-sync python -B -m tests.check_agent_media output/20261231_075347_3638
ffprobe -v error -show_entries stream=codec_name,width,height,duration,nb_frames:format=duration,size -of json output/20261231_075347_3638/final.mp4
```

17 test unittest đạt. Bao gồm AppTest khởi tạo Home không inference, đổi provider, lưu YAML tạm và nạp lại, mock API và CLI, Unicode, lỗi định dạng, snapshot qua task, hạn mức, timeout, cancellation và kiểm tra Windows từ chối tiến trình con thật. Smoke test Streamlit thực tế trên cổng loopback tạm trả `/_stcore/health = ok`, đã dừng server thử. Sandbox hạn chế socketpair của asyncio và cache uv nên chạy test bằng môi trường dự án bên ngoài sandbox. Kiểm tra media sử dụng Python trong chính .venv. Git diff --check sạch.

Lệnh live đã sử dụng là `uv run --no-sync python -B -m tests.verify_agent_video live`. Không chạy lại khi đã có cache. Nếu chỉ cần dựng lại, dùng `uv run --no-sync python -B -m tests.verify_agent_video replay` để đọc JSON sẵn có, không gọi Codex, vẫn cần mạng cho TTS. Không tạo lại live trong CI.

## Giới hạn còn lại

- Chỉ Windows với bản Codex đã kiểm chứng, tài khoản ChatGPT và CLI chính thức. Không hỗ trợ Antigravity, Copilot, API vision qua Agent, tool tùy ý hay thực thi Agent từ xa. Cờ unified_exec vẫn có thể báo true khi thử tắt, nên giới hạn tiến trình Windows và việc tắt shell_tool là quan trọng. Kiểm thử đã xác nhận tiến trình con bị chặn. Job Object không phải sandbox ACL cho mọi truy cập tệp hoặc mạng của chính binary. Không chứng minh cách ly tuyệt đối khỏi mọi tệp người dùng hay chính sách quản trị máy. Không dùng binary, template hoặc máy đa người dùng không đáng tin.
- Số liệu token từ sự kiện thành công, không phải trần chi phí. Đăng nhập không đảm bảo quota. Các workflow đóng có thể sinh text riêng bên ngoài Python. Phiên bản API thương mại, các workflow media và asset analysis chưa được thử live. Test WebUI dùng AppTest, không thao tác trình duyệt thủ công từ đầu đến cuối. Video thật được dựng qua core. Các thay đổi tiếp sau lượt live được kiểm tra offline, không phát thêm lượt Codex.
- Nếu dùng ngôn ngữ khác cần chọn voice tương ứng. Không có chặn hiện tại cho đường video static tiếng Anh đã kiểm chứng. Không commit hoặc push.
