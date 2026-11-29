# SAT-Based Exact Solving for the Social Golfer Problem

Bài tập lớn số 2 của Nguyen Viet Nhuong và Tran Cam Son. Chương trình tìm lịch khả thi cho \(g\) nhóm, \(p\) người mỗi nhóm và \(w\) tuần. Mỗi người chơi tham gia đúng một nhóm mỗi tuần, và mỗi cặp người chơi gặp tối đa một lần.

## Phạm vi nhánh nvn

Nhánh của Nguyen Viet Nhuong chứa mã xây dựng mô hình SGP, các mã hóa SAT và phần tích hợp bộ giải. Tran Cam Son (TV2) phụ trách bộ kiểm thử và kết quả thực nghiệm.

- [sgp/problem.py](sgp/problem.py) định nghĩa instance, quy tắc phá đối xứng và điều kiện để lịch hợp lệ.
- [sgp/sat.py](sgp/sat.py) dựng công thức CNF, mã hóa kích thước nhóm, ngăn gặp lại và giải mã nghiệm thành lịch.
- [sgp/exact.py](sgp/exact.py) xây dựng các mô hình đối chứng cho Gurobi, CPLEX MIP, CP Optimizer và CP-SAT.
- [sgp/runner.py](sgp/runner.py) gọi bộ giải, quản lý ngân sách thời gian và kiểm chứng lịch trả về.

## Cài đặt

Chạy các lệnh sau từ thư mục gốc để dùng bộ giải SAT qua PySAT.

~~~powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
~~~

Để dùng thêm các backend MIP và CP, chạy `python -m pip install -e ".[exact]"`. CP Optimizer cần tệp thực thi `cpoptimizer` trên PATH hoặc qua `--cpoptimizer <path>`. Gurobi và CPLEX sử dụng giấy phép trên máy. Lệnh `python -m sgp doctor` kiểm tra các backend và môi trường cài đặt.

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

## Chạy benchmark cho phần thực nghiệm của TV2

~~~powershell
python -m sgp benchmark --config config/benchmark.json --output tmp/benchmark
python -m sgp analyze --results tmp/benchmark
python -m sgp benchmark --config config/benchmark_extended.json --output tmp/extended
python -m sgp analyze --results tmp/extended
~~~

Dùng thư mục đầu ra mới cho mỗi phiên. Mỗi solver chạy tuần tự với một worker. Lệnh `benchmark` ghi nhật ký JSONL sau từng lượt, lưu lịch SAT đã xác thực và đối chiếu các kết quả SAT/UNSAT trên cùng instance. Lệnh `analyze` tổng hợp số lượt theo trạng thái và trung vị thời gian giải của các lượt SAT/UNSAT vào `processed/summary.csv` và `processed/summary.json`.
