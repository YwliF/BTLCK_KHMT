# Phân tích yêu cầu Bài tập lớn số 2

Đề chính thức gồm 2 trang. Bảng chủ đề đặt Social Golfer Problem ở dòng 6 và yêu cầu tham khảo encoding trong bài báo. Phần II yêu cầu thực nghiệm so sánh SAT với CPLEX CP Optimizer, CPLEX MIP, Gurobi và CP-SAT. Nhóm gồm hai tác giả đã được cung cấp tên. Việc đăng ký với giảng viên là thủ tục của nhóm, hiện chưa có thông tin xác nhận.

Đọc bản thảo SGP 36 trang và mẫu 32 trang, gồm cả bảng kết quả ở phụ lục. Đối chiếu trực quan công thức NSC và trang đầu bản thảo mẫu. Mẫu có bìa Editorial Manager và các liên kết của hệ thống biên tập. Phần bản thảo khoa học dùng Elsevier CAS một cột, với ARTICLE INFO, ABSTRACT, mục đánh số, hình và bảng có chú thích. Yêu cầu LaTeX của đề chính thức ưu tiên hơn định dạng IEEE nêu trong lời nhắc.

## Ánh xạ yêu cầu bắt buộc

| Yêu cầu | Mã và hiện vật | Kiểm tra | Mục báo cáo |
|---|---|---|---|
| Đặc tả tổng quát g, p, w và mô hình tương đương | `sgp/problem.py`, `sgp/sat.py`, `sgp/exact.py` | Nghiệm nhỏ SAT/UNSAT và miền suy biến | 2–3 |
| Encoding theo bài báo, NSE với NSC, SB1 và SB2 | `sgp/sat.py` | Vét cạn gán Boolean nhỏ và bật/tắt symmetry | 3 |
| So sánh SAT với CPLEX CP Optimizer, CPLEX MIP, Gurobi và CP-SAT | `sgp/exact.py`, `sgp/benchmark.py` | Mô hình thử license, kiểm thử tích hợp, đối chiếu trạng thái | 3–4 |
| Instance lớn và benchmark chuẩn của bài báo | `config/benchmark.json`, `results/raw/` | Đối chiếu cấu hình và manifest | 4 |
| Giới hạn thời gian, số đo, cấu hình, lưu nghiệm và kiểm chứng độc lập | `sgp/runner.py`, `sgp/problem.py`, `results/` | Test timeout, nghiệm sai, CLI và đối chiếu dữ liệu | 4 |
| Hình thực nghiệm dùng cnsplots | `sgp/analysis.py`, `results/figures/` | Xác nhận backend và kiểm tra hình | 4 |
| Bản thảo khoa học Elsevier cas-sc và mục Data Availability | `report/main.tex`, `report/references.bib` | Build, kiểm tra log, kết xuất và đọc PDF | Toàn văn |
| Liên kết kho mã và kết quả | Data Availability, README | Kiểm tra Git remote hoặc URL do nhóm cung cấp | Data Availability |

## Lựa chọn thực nghiệm

- Bài báo dùng biến gán ba chỉ số, NSE (1)–(12), so sánh TME/SCE và thay bộ đếm Exactly-K. Đề yêu cầu tham khảo phương pháp bài báo, không chỉ định tái lập mọi hàng trong bảng. Chọn NSE/NSC làm cấu hình chính, ba biến thể Exactly-K và một mã hóa cặp gặp có biến phụ làm đối chứng có kiểm soát.
- Binary, commander, product và sequential counter là các lựa chọn đề khuyến khích cho AMO/ALO. ALO dùng một mệnh đề dương. Các mã hóa AMO chỉ tác động tới phần nhiều nhất một; Exactly-p dùng một nhóm cấu hình riêng.
- Đề không chốt danh sách solver SAT, timeout, số seed hay số instance. Dùng Glucose, CaDiCaL và MiniSat qua PySAT. Kissat 4.0.4 thông qua PySAT gặp lỗi truy cập bộ nhớ khi nạp CNF SGP trên Windows. CPLEX MIP, Gurobi, CP Optimizer và CP-SAT dùng một luồng và hai seed cố định. Benchmark ghi hỗ trợ seed theo backend.
- Bài báo có thêm các điều kiện cho (p)-(p)-((p+1)). Benchmark chính dùng hai symmetry break tổng quát của (11)–(12), để giữ cùng quy tắc giữa các mô hình. SB2 chuẩn hóa nhãn nhóm sau tuần đầu. Hai quy tắc vẫn giữ khả thi khi bật cùng nhau.
- Báo cáo dùng đúng metadata tác giả cung cấp. Dữ liệu, mã và hướng dẫn được lưu trong workspace. Một URL truy cập được để nộp bài cần kho do nhóm chỉ định hoặc công bố.
