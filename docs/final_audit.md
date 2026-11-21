# Đối chiếu sản phẩm cuối

## Triển khai và kiểm thử

- `sgp/problem.py` nhận mọi bộ \(g,p,w\) nguyên dương và kiểm chứng độc lập kích thước, roster và cặp gặp.
- `sgp/sat.py` triển khai NSE/NSC với hai điều kiện phá đối xứng. Các đối chứng gồm ba lựa chọn Exactly-\(p\) của PySAT, năm lựa chọn AMO và phép thay mệnh đề cặp trực tiếp bằng cờ gặp.
- `sgp/exact.py` triển khai hai bộ MIP trên cùng mô hình nhị phân, DOcplex với CP Optimizer, và OR-Tools CP-SAT. Probe ghi loại license nếu đọc được và giới hạn đã áp dụng. Phiên benchmark giữ nguyên license hiện có.
- `tests/test_sgp.py` chạy 33 test đạt, gồm vét cạn ngưỡng NSC và AMO kích thước nhỏ, SAT/UNSAT cho năm phương pháp, lỗi validator, timeout và vòng lưu/đọc lịch qua CLI.

## Thực nghiệm

- 186 lượt trên 11 instance, gồm 113 SAT, 34 UNSAT, 23 TIMEOUT và 16 LICENSE_LIMIT. Toàn bộ 113 lịch đã được đọc lại từ JSON và xác thực. JSON, JSONL và CSV đối chiếu đúng với ma trận thí nghiệm.
- Không có lịch INVALID và không có instance đồng thời được báo SAT và UNSAT.
- Gurobi Academic 13.0.3, CPLEX MIP 22.2.0.0 và CP Optimizer 22.2.0.0 đều giải được mô hình probe. Loại giấy phép CPLEX MIP chưa xác minh được, nên 14 lượt bị chặn theo ngưỡng Community. CP Optimizer báo giới hạn kích thước ở hai lượt `9-9-10` dù probe trả cờ Non-Community.
- Hai phương án MiniSat và các mô hình phi SAT trong bộ *paper* chưa ra quyết định cho `6-3-8`, `8-4-8` và `9-9-10` trong ngân sách 5 giây. Những trường hợp này xuất hiện nguyên trạng trong dữ liệu và bài báo.
- cnsplots tạo ba biểu đồ về thời gian, kích thước CNF và tỷ lệ giải trong `results/figures/`. `results/processed/summary.csv` tổng hợp theo cấu hình.

## Báo cáo và dữ liệu

- `report/main.tex` dùng lớp Elsevier `cas-sc` theo đề Assignment 2, với mục Data Availability dẫn tới kho của nhóm. Bản PDF nằm ở `output/pdf/sgp-report.pdf`.
- Mẫu tham chiếu có bìa và liên kết Editorial Manager do hệ thống xuất bản tạo. Bản thảo của nhóm bắt đầu từ trang bài báo khoa học. Tên tác giả và đơn vị lấy từ yêu cầu của người dùng.
- Các kết luận định lượng đến từ phiên đo có trong `results/raw/`. Chênh lệch rất nhỏ dưới mili giây và thứ hạng trên bài lớn cần nhiều lượt lặp và ngân sách dài hơn để đánh giá.
