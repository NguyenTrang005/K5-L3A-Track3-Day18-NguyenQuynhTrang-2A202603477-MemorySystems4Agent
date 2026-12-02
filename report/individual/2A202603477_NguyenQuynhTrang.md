# Báo cáo cá nhân — Day18 Track3: Memory Systems for AI Agent

## Thông tin và cách tái hiện

- Họ và tên: Nguyễn Quỳnh Trang.
- MSSV: 2A202603477.
- Thông tin cá nhân lấy theo tên thư mục bài làm, cần người học đối chiếu trước khi nộp.
- Repo: https://github.com/NguyenTrang005/K5-L3A-Track3-Day18-NguyenQuynhTrang-2A202603477-MemorySystems4Agent
- Commit nền: fab9df1fdb1654067011e421e7fe56078792d5dc.
- Commit chứa code/test/log đã kiểm chứng: 5ac35ccdeb61a37b55c48802e5f482f3abea5c05. [execution.json](../../lab/results/execution.json) ghi SHA-256 từng file code/test đã kiểm tra, phiên bản môi trường, lệnh và exit code. Log được thu trước khi tạo commit; SHA-256 đã được đối chiếu lại trước khi commit và khớp toàn bộ source.
- Môi trường kiểm tra cuối: Windows, Python 3.12.10, pytest 8.4.2, python-dotenv 1.0.1, tabulate 0.9.0 trong .venv.
- Tên repo hiện dùng L3A, khác mẫu L34 của đề. Tên đề nghị: K5-L34-Track3-DAY18-NguyenQuynhTrang-2A202603477-MemorySystems4Agent.

Tái hiện từ root repo bằng PowerShell:

~~~powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r lab/config/requirements.txt
.venv\Scripts\python.exe lab/tools/check_frozen.py
.venv\Scripts\python.exe lab/tools/test_lab.py lab/tests/autograder -q
.venv\Scripts\python.exe lab/tools/test_lab.py lab/tests/student -q
.venv\Scripts\python.exe lab/tools/test_lab.py -q
.venv\Scripts\python.exe lab/src/benchmark.py
.venv\Scripts\python.exe lab/src/benchmark.py
~~~

Benchmark tạo agent và state tạm mới riêng cho từng suite/agent, tự dọn state tạm khi xong. Hàm load_config của đề có thể tạo thư mục state mặc định rỗng; hồ sơ benchmark chỉ ghi trong thư mục tạm. Core không gọi API và không cần GPU/dịch vụ ngoài. .venv và state runtime được Git bỏ qua.

## Thiết kế CP1–CP3

Mã triển khai: [memory_store.py](../../lab/src/memory_store.py), [agent_baseline.py](../../lab/src/agent_baseline.py), [agent_advanced.py](../../lab/src/agent_advanced.py).

**Short-term:** Baseline lưu đầy đủ message user/assistant theo thread trong RAM. Agent đọc các khẳng định từ lịch sử user của thread đó; câu trả lời assistant không trở thành nguồn fact. Thread mới không nhận lịch sử cũ. Advanced dùng phần recent của CompactMemoryManager. Hai agent gắn thread với user sở hữu; user khác dùng lại thread bị từ chối bằng ValueError để tránh trộn lịch sử.

**Persistent:** Advanced lưu Markdown tại profiles/<sha256(user_id)>/User.md. Hash toàn bộ ID tránh traversal, tên Windows dành riêng và va chạm do thay ký tự trong slug; đường dẫn resolve phải nằm trong root. CRUD dùng UTF-8, edit thay đúng một lần; không tìm thấy trả False. Kích thước lấy theo byte thực của file. Hồ sơ lưu tám field gợi ý theo dạng dòng “- key: value”; ghi chú ngoài schema được giữ khi cập nhật. Agent đọc lại hồ sơ từ file khi trả lời. Instance mới giữ được profile, còn recent/summary trong RAM của instance cũ không được phục hồi.

**Compact:** Khi tổng estimate của summary và message vượt threshold, phần cũ được nén, giữ nguyên nội dung/thứ tự recent theo keep_messages. Summary mới hợp nhất fact có cấu trúc từ summary trước và fact mới; kèm tối đa sáu trích đoạn chủ đề duy nhất, mỗi đoạn tối đa 180 ký tự. Counter chỉ tăng khi có message cũ thực sự được chuyển vào summary, tách riêng từng thread. Threshold không phải trần tuyệt đối khi recent quá dài. Benchmark dùng mặc định threshold 600, keep_messages 4.

**Estimator:** Tokens = ceil(len(text.strip()) / 4), chuỗi rỗng bằng 0; hai agent dùng chung hàm. Đây là ước lượng để so sánh, không phải tokenizer của model thật.

**Correction/nhiễu:** Extraction dựa trên khẳng định về bản thân, không tra expected_contains hoặc tên user/địa danh cố định. Câu hỏi, yêu cầu “nhắc lại”, giả định, câu đùa và mệnh đề phủ định bị bỏ qua. Khẳng định mới cập nhật cùng field theo thứ tự thời gian. Ví dụ “Tôi không còn ở Quy Nhơn, giờ mình chuyển sang sống ở Lào Cai” đổi nơi ở thành Lào Cai. “Tokyo chỉ là nơi đi họp” không đổi nơi ở; làm việc từ xa không phải tên nghề. Profile mới có ưu tiên khi summary còn chứa fact cũ.

Response offline chọn các field liên quan từ memory. Chưa biết thì trả lời chưa có thông tin. Đây là mô phỏng truy xuất xác định, không phải hội thoại từ LLM. Style được lưu và nhắc lại; response chưa bảo đảm thực hiện yêu cầu trình bày như đúng ba bullet.

## Hai bảng benchmark CP4

Nguồn trực tiếp: [benchmark.txt](../../lab/results/benchmark.txt). [benchmark-repeat.txt](../../lab/results/benchmark-repeat.txt) có output giống lần đầu từng byte.

### Standard benchmark

| Agent | Agent tokens only | Prompt tokens processed | Cross-session recall | Response quality | Memory growth (bytes) | Compactions |
|---|---:|---:|---:|---:|---:|---:|
| Baseline | 2896 | 13096 | 0.000 | 1.000 | 0 | 0 |
| Advanced | 3131 | 20173 | 1.000 | 5.000 | 325 | 0 |

### Long-context stress benchmark

| Agent | Agent tokens only | Prompt tokens processed | Cross-session recall | Response quality | Memory growth (bytes) | Compactions |
|---|---:|---:|---:|---:|---:|---:|
| Baseline | 2666 | 22340 | 0.000 | 1.000 | 0 | 0 |
| Advanced | 2737 | 9903 | 1.000 | 5.000 | 314 | 17 |

[benchmark.py](../../lab/src/benchmark.py) nạp turns theo thứ tự. Ngay sau mỗi conversation, từng câu recall dùng thread mới riêng. Các conversation cùng user trong suite dùng chung profile. expected_contains chỉ được hàm chấm đọc sau khi agent trả lời.

- **Agent tokens only:** tổng estimate(user hiện tại) + estimate(response) của tất cả lượt training/recall; không cộng lại lịch sử.
- **Prompt tokens processed:** cộng context mỗi lượt. Baseline tính toàn bộ lịch sử và user mới; Advanced tính profile, summary, recent chứa user mới. Assistant hiện tại chỉ đi vào prompt ở lượt sau.
- **Recall:** chuẩn hóa Unicode NFC và casefold. Đủ mọi expected được 1; có một phần được 0.5; không có hoặc expected rỗng được 0. Lấy trung bình từng câu recall.
- **Quality:** Q = 4R + 0.5N + 0.5C. R là recall; N = 1 nếu response không rỗng sau strip; C = 1 nếu độ dài sau strip từ 1 đến 600 ký tự. Q nằm trong 0–5. Đây là heuristic, không đo ngữ nghĩa hoặc độ tự nhiên. Baseline vẫn được 1 điểm hình thức khi không nhớ đúng.
- **Memory growth:** tổng byte profile của các user sau suite trừ trước suite, mỗi user tính một lần. Không bao gồm RAM, cache, kích thước thư mục hay byte ghi lặp lại.
- **Compactions:** tổng counter mọi thread training/recall.

## Phân tích và test CP5

**Persistence/recall:** Baseline đạt recall 0 vì mỗi câu kiểm tra dùng thread mới, đúng thiết kế within-session. Advanced đạt 1 trên 14 câu Standard và 3 câu Stress; kết quả này chỉ phản ánh dữ liệu đã chạy. Test riêng còn khởi tạo Advanced mới từ cùng state_dir rồi hỏi tên/nơi ở trong thread khác để chứng minh đọc lại từ đĩa.

**Chi phí:** Standard có nhiều thread ngắn, không compact. Advanced đọc profile mỗi lượt nên prompt tăng từ 13.096 lên 20.173, khoảng 54,0%. Agent tokens only cũng tăng vì câu recall chứa thêm thông tin đúng. Stress có một thread dài; 17 lần compact giảm prompt từ 22.340 xuống 9.903, khoảng 55,7%, dù tokens hội thoại nhỉnh hơn Baseline. Không thể dùng tokens hội thoại thay cho chi phí context lặp lại.

**Memory growth:** Baseline bằng 0; Advanced tăng 325 byte ở Standard và 314 byte ở Stress. Cập nhật cùng field thay giá trị cũ, không nối toàn bộ transcript. Tuy nhiên độ dài giá trị/ghi chú vẫn có thể tăng; schema không phải giới hạn dung lượng tuyệt đối. Chưa đo RAM thực, thời gian xử lý, I/O tích lũy hay chi phí model tóm tắt thật.

**Bằng chứng:** [pytest-core.txt](../../lab/results/pytest-core.txt) ghi 27 passed; [pytest-student.txt](../../lab/results/pytest-student.txt) ghi 8 passed; [pytest-all.txt](../../lab/results/pytest-all.txt) ghi 55 passed. [frozen.txt](../../lab/results/frozen.txt) xác nhận 39/39 file khóa khớp manifest. Output lưu trực tiếp từ stdout/stderr chương trình; các lệnh đều exit 0.

Bốn test scaffold đã hoàn thiện trong [test_agents.py](../../lab/tests/student/test_agents.py):

1. CRUD User.md, edit một lần, user độc lập, byte UTF-8 và ID chứa đường dẫn.
2. Nén lặp lại, giữ tên ban đầu trong summary, recent đúng nội dung/thứ tự và counter riêng.
3. Baseline nhớ cùng thread/quên thread mới; Advanced nhớ sau instance mới, áp dụng correction, tách user.
4. So prompt hai agent trên lịch sử dài và kiểm tra compact.

Bốn test bổ sung kiểm tra: correction nghề ngoài dataset kèm nhiễu nơi họp; yêu cầu recall không có dấu hỏi không sửa profile; làm việc từ xa không thay nghề; profile đã correction thắng summary cũ và giữ ghi chú Markdown tự do.

**Lỗi thực tế đã sửa:** Phiên bản đầu nhận “Nhắc lại giúp mình tên và style trả lời mình thích…” thành tên mới, làm hỏng profile Stress. Sửa bằng cách bỏ qua yêu cầu recall và yêu cầu mẫu tên là khẳng định rõ. Regression test so file trước/sau và kiểm tra tên thật vẫn được trả về. Lỗi tách dấu phẩy từng làm mất phần sau danh sách quan tâm; hiện extraction đọc danh sách trên cả câu, test dùng Rust, cơ sở dữ liệu và hệ phân tán thay cho nội dung dataset.

**Giới hạn:** Regex có thể bỏ sót hoặc hiểu sai cách diễn đạt khác, phủ định nhiều tầng và mỉa mai. Fact sai có thể ảnh hưởng nhiều phiên. Summary chỉ giữ fact schema và trích đoạn giới hạn; có thể mất số liệu, diễn giải và chủ đề rất cũ ngoài schema. Chưa đo recall ngữ nghĩa bốn bản tin Stress sau nén. Khớp chuỗi có thể chấm đúng response chứa cả giá trị đúng lẫn sai; test correction kiểm tra thêm giá trị cũ không được xuất hiện. Quality 5/5 không chứng minh chất lượng LLM thật.

## Bonus và tự đánh giá

Không thực hiện confidence threshold, memory decay hoặc live mode. Hai hàm live tùy chọn báo NotImplementedError nếu gọi trực tiếp; reply core luôn offline. Không đề nghị cộng bonus cho extraction có cấu trúc.

| Tiêu chí | Tự đánh giá | Lý do |
|---|---:|---|
| C1 | 5/5 | Estimator chung, xác định |
| C2 | 10/10 | CRUD, isolation và đường dẫn có test |
| C3 | 13/15 | Nén giảm prompt, giữ fact; còn mất ý ngoài schema |
| C4 | 10/10 | Baseline đúng phạm vi thread/counter |
| C5 | 15/15 | Instance mới đọc hồ sơ; prompt gồm ba lớp |
| C6 | 8/10 | Có correction/nhiễu; chưa hiểu ngôn ngữ tùy ý |
| C7 | 10/10 | Đủ chỉ số và công thức quality |
| C8 | 10/10 | State sạch, thread recall riêng, hai lần giống nhau |
| C9 | 5/5 | Bốn test bắt buộc và bốn test bổ sung |
| C10 | 8/10 | Có báo cáo/log và commit code; còn tên repo và rà soát cá nhân |
| Tổng bắt buộc | 94/100 | Tự đánh giá, không phải điểm chính thức |
| Bonus | 0/10 | Không thực hiện |


## AI, tài liệu tham khảo và khó khăn

Có sử dụng OpenAI Codex để đọc yêu cầu, đề xuất/triển khai code, bổ sung test, chạy kiểm tra/benchmark, chẩn đoán lỗi.

Nguồn sử dụng trong repo: [RULES](../../docs/RULES.md), [contracts](../../docs/contracts.md), [exercises](../../docs/exercises.md), [RUBRIC](../../docs/RUBRIC.md), [SUBMISSION](../../docs/SUBMISSION.md), scaffold, vi_text.py, config.py và các test cho sẵn. Không sao chép lời giải ngoài, không sửa dữ liệu/autograder/manifest và không dùng số liệu ví dụ làm kết quả.

Khó khăn chính là phân biệt fact với câu hỏi/nhiễu, ưu tiên correction khi summary cũ còn tồn tại, và đo context lặp lại. Những lựa chọn cần người học giải thích được: vì sao profile thắng summary, tại sao prompt Standard tăng nhưng Stress giảm, và vì sao regex cùng recall khớp chuỗi chưa đủ đánh giá agent dùng thật.

