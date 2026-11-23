# SAT-Based Exact Solving for the Social Golfer Problem

Bài tập lớn số 2 của Nguyen Viet Nhuong và Tran Cam Son. Chương trình tìm lịch khả thi cho \(g\) nhóm, \(p\) người mỗi nhóm và \(w\) tuần. Mỗi người chơi tham gia đúng một nhóm mỗi tuần, và mỗi cặp người chơi gặp tối đa một lần.

## Cài đặt và kiểm tra

Chạy từ thư mục gốc. Môi trường tham chiếu dùng Python 3.13.15. Lệnh cài đặt thêm các thư viện Python và tạo CLI `sgp`. Có thể dùng `python -m sgp` trực tiếp từ thư mục dự án.

~~~powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[exact,test]"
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

## Tái lập benchmark

~~~powershell
python -m sgp benchmark --config config/benchmark.json --output tmp/benchmark
python -m sgp analyze --results tmp/benchmark
python -m sgp benchmark --config config/benchmark_extended.json --output tmp/extended
python -m sgp analyze --results tmp/extended
~~~

Dùng thư mục đầu ra mới cho mỗi phiên. Mỗi solver chạy tuần tự với một worker. Lệnh `benchmark` ghi nhật ký JSONL sau từng lượt, lưu lịch SAT đã xác thực và đối chiếu các kết quả SAT/UNSAT trên cùng instance. Lệnh `analyze` tổng hợp số lượt theo trạng thái và trung vị thời gian giải của các lượt SAT/UNSAT vào `processed/summary.csv` và `processed/summary.json`.

- [Phiên chính](results/raw/runs.csv) gồm 186 lượt trên 11 instance với 113 SAT, 34 UNSAT, 23 TIMEOUT và 16 LICENSE_LIMIT. [Lịch nghiệm](results/solutions/) · [Thống kê](results/processed/summary.csv).
- [Phiên bổ sung](results/extended/raw/runs.csv) gồm 12 lượt trên ba instance với ngân sách giải 20 giây. Ba lượt tìm được lịch hợp lệ cho `8-4-5`, chín lượt hết thời gian. [Lịch nghiệm](results/extended/solutions/).
