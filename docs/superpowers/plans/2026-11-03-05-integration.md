# 整合與展示驗收 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` or `superpowers:executing-plans` to implement this plan task by task. Checkboxes track execution.

**Goal:** 將硬體、控制、辨識、資料與網站組合為可在教室區網重複展示的系統，並保留測試證據與故障處理方式。

**Architecture:** 控制程序擁有 GPIO 與攝影機辨識工作者，完成事件直接交 SQLite 資料核心；FastAPI 是獨立網站程序，唯讀查詢個人資料。Pi 開機時先確保泵關，再啟動服務。實體停泵開關不依賴兩個程序。

**Tech Stack:** Raspberry Pi OS 64-bit、Python、systemd、pytest、USB 攝影機、實際水路與量杯。

**Spec:** [智慧飲水系統設計](../specs/2026-11-03-water-dispenser-design.md)

## Global Constraints

- 先通過第 00 至 04 階段各自的軟體與硬體關卡；缺一不可用「整合成功」取代。
- 第一版只對指定杯款、杯口對齊標記、固定光線與現場區網宣稱可用。
- 已辨識成員才保存紀錄；訪客與攝影機故障時可安全取水但不入庫。
- 正常退出、可捕捉例外、Pi 重啟與安全感測故障須驗證停泵；強制終止或程序卡住時不能聲稱軟體保證停泵，需由現場人員使用實體開關。未來若要無人值守，需另增獨立硬體逾時切斷機制。

## Review Focus

分別驗收網站服務停止、SQLite 寫入失敗、攝影機拔除、控制程序可捕捉例外、Pi 重新開機五種情況：網站／攝影機故障不影響本地安全控制，攝影機故障以訪客取水；感測故障須停泵；資料庫失敗不得把未保存事件呈現為已保存。強制終止另測實體開關處置，不宣稱軟體自動停泵。

---

### Task 1：整合啟動與可重現設定

**Files:** Create `raspberry_pi/main.py`, `deploy/water-control.service`, `deploy/water-web.service`, `docs/runbook.md`; update `README.md` 與各模組 README；Test `tests/integration/test_startup.py`。

**Interfaces:** `python -m raspberry_pi.main` 啟動本機控制程序；`uvicorn raspberry_pi.api.app:create_app --factory` 啟動網站。正式 service 的執行使用者、資料路徑、環境設定與相依順序須在 `docs/runbook.md` 寫明；所有秘密與實際校正值留在本機忽略檔案。

- [ ] 先寫無硬體啟動測試：缺少校正檔或 GPIO 初始化失敗時拒絕啟泵；正常退出與可捕捉例外時要求關泵；確認 `pytest tests/integration/test_startup.py -q` 因功能缺少而失敗。
- [ ] 實作啟動入口與 systemd 單元，網站程序沒有 GPIO 權限；寫入安裝、啟動、停用、日誌、資料備份與緊急停泵指令。
- [ ] 跑 `pytest tests/integration/test_startup.py -q` 與 `pytest -q`；在 Pi 上重開機一次，檢查服務狀態與開機期間泵保持關閉，另記實機結果。

### Task 2：假設備端到端測試

**Files:** Create `tests/integration/test_dispense_flow.py`；必要時修正跨模組契約，並同步更新各計畫的介面文件。

**Interfaces:** 以假感測器、假泵、假攝影機與暫存 SQLite 串接同一正式控制流程，不另寫一套測試專用商業邏輯。

- [ ] 先寫並確認失敗：已建檔成員完成一次出水寫入一筆；訪客與攝影機故障可出水而不入庫；杯子移開、水位到線、無回波、無流量與逾時都停泵；SQLite 寫入失敗不讓泵重啟。
- [ ] 修正接合點直到 `pytest tests/integration/test_dispense_flow.py -q` 通過，再跑完整 `pytest -q`；任何資料契約變更都同步更新設計與模組 README。

### Task 3：Pi 帶水展示與驗收紀錄

**Files:** Create `docs/acceptance.md`; update `docs/calibration.md`, `docs/roadmap.md`, `README.md` 的實際狀態。

**Interfaces:** `docs/acceptance.md` 對每個情境記日期、器材型號、杯位、預期、實測、影片／照片位置與通過／失敗；測試資料與人臉影像不得提交。

- [ ] 先逐項確認實體停泵開關、供電、GPIO 電位、漏水與指定杯口標記；任一未通過就不做帶水自動出水。
- [ ] 指定杯位連續取水 10 次並量杯比對：不得溢出；記錄每次量測 mL 與網站紀錄 mL，若誤差超過 10% 回到流量校正。已建檔成員與訪客各重複測試，訪客不得在資料庫出現。
- [ ] 分別測杯子移開、感測讀值失效、攝影機中斷、網站停止、資料庫寫入失敗、控制程序正常退出／可捕捉例外、Pi 重啟及實體開關；逐項記錄預期的泵狀態和資料紀錄。另在無水假負載測強制終止，由現場人員以實體開關切斷並記錄軟體無法保證的界線。
- [ ] 在同一區網以手機與筆電驗證登入、每日總量、次數、歷史圖表及帳號隔離。更新 `docs/acceptance.md`，明確分開「程式測試通過」、「Pi 實機通過」與「帶水展示通過」；失敗項目不得被 README 寫成已完成。
