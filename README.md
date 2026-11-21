# Solving the Social Golfer Problem Using SAT-Based Methods

Bài tập lớn số 2 của Nguyen Viet Nhuong và Tran Cam Son. Chương trình tìm lịch khả thi cho \(g\) nhóm, \(p\) người mỗi nhóm và \(w\) tuần. Mỗi người chơi tham gia đúng một nhóm mỗi tuần, và mỗi cặp người chơi gặp tối đa một lần.

## Cài đặt và kiểm tra

Chạy từ thư mục gốc. Môi trường tham chiếu dùng Python 3.13.15. Lệnh cài đặt thêm các thư viện Python và tạo CLI `sgp`. Có thể dùng `python -m sgp` trực tiếp từ thư mục dự án.

~~~powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[exact,plots,test]"
python -m sgp doctor
python -m pytest -q
~~~

CP Optimizer cần tệp thực thi `cpoptimizer` tương thích với DOcplex, trên PATH hoặc qua `--cpoptimizer <path>`. Gurobi và CPLEX dùng license đã cấu hình của máy. `doctor` chạy mô hình nhỏ và chỉ in thông tin đã lọc. Với Gurobi Academic WLS, cần kết nối đến dịch vụ license đã thiết lập. Để tích hợp Gurobi vào pytest, đặt `$env:SGP_TEST_GUROBI = "1"` trước khi chạy.

Gurobi 13.0.3 xác nhận Academic. CP Optimizer 22.2.0.0 trả cờ Non-Community trong probe và báo giới hạn kích thước trên `9-9-10`. CPLEX MIP 22.2.0.0 giải được probe, hiện chưa xác định được loại license nên áp dụng mức Community 1.000 biến và 1.000 dòng. Trạng thái `LICENSE_LIMIT` có thể đến từ kiểm tra trước khi nạp hoặc lỗi kích thước của solver. Thông tin phiên bản, phần cứng, giới hạn và tham số đã dùng nằm trong [environment.json](results/raw/environment.json).

## Giải và kiểm chứng một instance

~~~powershell
python -m sgp solve 3 3 4 --output tmp/example.json
python -m sgp validate tmp/example.json
python -m sgp solve 4 4 5 --solver cadical195 --size cardnet --amo binary --timeout 10
python -m sgp solve 6 3 6 --solver m22 --pairs meet --amo sequential --model-timeout 15
python -m sgp solve 3 3 4 --method cplex-cp --timeout 5
python -m sgp solve 3 3 4 --method cplex-mip
python -m sgp solve 3 3 4 --method gurobi
python -m sgp solve 3 3 4 --method cp-sat
~~~

- `--size` chọn NSC, sequential counter, cardinality network hoặc totalizer cho Exactly-\(p\).
- `--amo` áp dụng cho ràng buộc nhiều nhất một. `--pairs direct` dùng mệnh đề bốn literal, còn `--pairs meet` dùng cờ gặp theo tuần.
- SB1/SB2 mặc định bật. `--no-symmetry` tắt cả hai cho phép thử đối chứng.
- `--timeout` giới hạn giải. `--model-timeout` giới hạn khởi động, tạo và nạp mô hình. Lịch JSON dùng chỉ số người chơi từ 0 và chỉ được lưu sau khi xác thực.
- `SAT` và `UNSAT` có mã thoát 0. `TIMEOUT`, `UNKNOWN`, `ERROR`, `INVALID` và `LICENSE_LIMIT` có mã thoát 2. Khi `validate` phát hiện lịch sai, mã thoát là 1.

## Tái lập benchmark và biểu đồ

~~~powershell
python -m sgp benchmark --config config/benchmark.json --output results-reproduction
python -m sgp analyze --results results-reproduction --report-dir tmp/report-reproduction
~~~

Mỗi lệnh benchmark chạy tuần tự, một worker mỗi solver. Cấu hình công bố gồm 186 lượt trên 11 instance, với hai seed nếu API hỗ trợ. Chọn thư mục kết quả mới cho mỗi lần chạy. Nhật ký JSONL được ghi sau từng lượt. File CSV/JSON tổng hợp và kiểm tra đối chiếu được ghi khi kết thúc.

- [Dữ liệu CSV](results/raw/runs.csv), [dữ liệu JSON](results/raw/runs.json) và [thống kê tổng hợp](results/processed/summary.csv).
- [Kết quả đối chiếu](results/processed/audit.json) và lịch JSON trong `results/solutions/`.
- Biểu đồ PDF và PNG trong `results/figures/`, được tạo bằng cnsplots. Lệnh `analyze` tạo lại biểu đồ và bảng LaTeX từ dữ liệu gốc.

186 lượt công bố gồm 113 SAT, 34 UNSAT, 23 TIMEOUT và 16 LICENSE_LIMIT. Ba instance lớn trong bộ *paper* không có quyết định trong ngân sách 5 giây. Báo cáo phân biệt rõ phiên chạy hết thời gian ở giai đoạn dựng CNF với giai đoạn giải.

## Biên dịch báo cáo

Báo cáo theo Elsevier CAS single-column do đề chính thức yêu cầu. Cài pdflatex, BibTeX, gói `els-cas-templates` và các phụ thuộc, bao gồm `wrapfig`, thông qua bản phân phối TeX. Có thể đặt lớp `cas-sc.cls` và `cas-common.sty` từ gói CAS chính thức trong một thư mục riêng rồi truyền `--tex-inputs <directory>`. [Gói CAS trên CTAN](https://ctan.org/pkg/els-cas-templates).

~~~powershell
python -m sgp analyze
python scripts/build_report.py
~~~

File PDF tạo tại [output/pdf/sgp-report.pdf](output/pdf/sgp-report.pdf). Văn bản thảo luận trong `report/discussion.tex` diễn giải phiên đo công bố. Khi dùng một benchmark mới cho báo cáo, cập nhật diễn giải theo số đo mới và tạo dữ liệu ở thư mục `results/` của bản sao nghiên cứu.

## Tài liệu dự án

- [Phân tích yêu cầu](docs/requirements_analysis.md) đối chiếu đề với mã, kiểm thử và báo cáo.
- [Đối chiếu sản phẩm cuối](docs/final_audit.md) ghi phạm vi, kết quả và giới hạn.
- [Kho mã và dữ liệu](https://github.com/YwliF/BTLCK_KHMT).
