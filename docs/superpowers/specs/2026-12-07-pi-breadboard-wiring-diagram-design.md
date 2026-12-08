# Pi 5、麵包板、LCD、PIR 與超音波感測器接線圖設計

## 目的與範圍

製作一個可離線開啟的單一 HTML 接線圖，讓使用者把已能運作的 SPI LCD **供電**、PIR 整體接線改由 MB102 麵包板分配，再加入照片確認為 US-100／Y401 的五孔超音波感測器。LCD 的 SPI／控制線保持 Pi 直連，LCD 與 PIR 的 GPIO 編號不變，因此搬線本身不需改現有辨識程式。依使用者後續要求，同頁增加 YF-S401 水流量計與 HW-307／FL-3FF-S-Z 繼電器模組的**候選擴充規劃**，與現有可搬線路徑明確區分。超音波、流量與繼電器程式均不在這張圖的工作範圍；新增設備日後仍需軟體支援。

## 做法選擇

- **供電及感測器經 MB102（使用者選定）**：LCD CS／RESET／DC／MOSI／SCK 保留直連 Pi；LCD VCC／GND／LED、PIR 和 US-100 用麵包板分配。保留高速 SPI 的現有穩定接法；Pi 的 GPIO 腳位不改。
- **全線經麵包板**：全部線都有指定 A–E 排號，但 LCD 目前 32 MHz SPI 會多經接點與線長，使用者選擇優先保留其穩定性。
- **40-pin 排線轉接板**：整理 Pi 接點較容易，但使用者未說已有轉接板，且仍增加 SPI 線長；不作為本圖的必要器材。

## 電氣與器材條件

- Pi 5 的 GPIO 是 3.3V 邏輯，不可承受 5V 輸入。Pi header 方向與電源軌是否分段須以實物和斷電導通量測核對。
- 使用者正反面照片可讀到 `US-100`、`Y401`、`VCC`、`TRIG/TX`、`ECHO/RX` 和兩個 `GND`。背面中央黑色跳帽看似仍插在模式針腳上；圖中將它標成「依照片看似插著，斷電後拔除並再核對」，採 3.3V 供電的 TRIG／ECHO 模式。若跳帽沒有拔除，US-100 會使用 UART 模式，不能套用圖中的 TRIG／ECHO 接法。
- PIR 曾由使用者回報接 5V、GPIO27 與 GND，並在 Pi 上讀到高電位；OUT 相對 GND 的實際最高電壓仍未量測。圖上保留 GPIO27 及原接法，但在 PIR OUT 到 GPIO27 的路徑標示「量測 ≤3.3V 才接上」。
- 使用者新照片確認繼電器板背 `HW-307`、繼電器本體 `FL-3FF-S-Z 5VDC`、螺絲端子側有常開／公共／常閉標示。照片遮住三針控制端的絲印，無法從繼電器本體型號判定該板 `IN` 位置、觸發極性及 3.3V GPIO 直接相容性。候選控制位置保留，但模組供電、`IN` 與泵的電源線不列為可施工接線。觸點印字是電阻性負載額定，不能代替 5V 水泵啟動電流與感性負載驗證。
- 使用者之前照片確認 YF-S401 紅／黃／黑三線與標籤。相符資料表在 5V 供電時給出脈波高電位 >4.7V，不能直連 Pi GPIO。候選方案使用兩個 10 kΩ 電阻分壓，名義 5V 脈波到 GPIO 約 2.5V；Pi 5 GPIO 的最小高電位 2.0V。真正上電前核對實物線色、供電、輸出型式與 Pi 側分壓電位；水流脈波係數以量杯校正，不套用其他版本數值。
- 不在麵包板上走水泵電流。泵只可考慮獨立的 5V 電源、保護／實體停泵與預設斷開的開關路徑；圖只標示分離的規劃區，不表示已通過負載與安全驗收。

## 接點與麵包板座標

以使用者的 MB102（830 孔）麵包板上半段、第 1–30 排為範本，不跨中段斷開的電源軌。左紅軌標 `3V3`，左藍軌標 `GND-L`；右紅軌標 `5V`，右藍軌標 `GND-R`。左右紅軌絕不可相連。兩條 GND 軌分別接 Pi GND，無須假定麵包板內部會互通。感測器訊號只在 A–E 同一編號排內相連；跨中央溝槽不導通。

| Net | Pi 5 實體腳／BCM | 麵包板位置 | 模組端 |
| :--- | :--- | :--- | :--- |
| 3V3 | Pin 1／3.3V | 左紅電源軌上段 | LCD VCC、LCD LED、US-100 VCC |
| 5V | Pin 2／5V | 右紅電源軌上段 | PIR VCC |
| GND-L | Pin 6／GND | 左藍電源軌上段第 2 孔 | LCD GND（第 4 孔）、US-100 第一個 GND（第 10 孔） |
| GND-R | Pin 14／GND | 右藍電源軌上段第 3 孔 | PIR GND（第 6 孔） |
| LCD CS | Pin 24／GPIO8 | 不經麵包板，維持直連 | LCD CS |
| LCD RESET | Pin 18／GPIO24 | 不經麵包板，維持直連 | LCD RESET |
| LCD DC | Pin 22／GPIO25 | 不經麵包板，維持直連 | LCD DC |
| LCD MOSI | Pin 19／GPIO10 | 不經麵包板，維持直連 | LCD SDI(MOSI) |
| LCD SCK | Pin 23／GPIO11 | 不經麵包板，維持直連 | LCD SCK |
| PIR OUT | Pin 13／GPIO27 | A13 ↔ E13；Pi 側最後接 | PIR OUT |
| US-100 TRIG | Pin 11／GPIO17 | A16 ↔ E16 | US-100 TRIG/TX |
| US-100 ECHO | Pin 15／GPIO22 | A17 ↔ E17 | US-100 ECHO/RX |
| YF-S401 脈波（**規劃**） | Pin 29／GPIO5 | 黃線→E20；10 kΩ R1：D20↔D24；10 kΩ R2：C24↔左 GND 軌第 24 孔；A24→Pi | 分壓後約 2.5V，量測後才能接 GPIO |
| 繼電器控制（**保留**） | Pin 31／GPIO6 | A28／E28 保留，暫不插線 | 三針絲印、觸發極性與 3.3V 相容性確認後再定案 |

LCD `SDO(MISO)` 與 US-100 第二個 `GND` 留空。LCD `LED` 接左 3V3 軌，與原本 Pi 實體 Pin 17 的 3.3V 等電位，不更改程式；Pi Pin 17 搬線後不再佔用。PIR OUT 的高電位量測未完成，不能把圖解讀為已通過電氣驗收。GPIO17／22 是新增超音波訊號的候選腳位，需與實體已佔用孔位再核對。

YF-S401 擴充時，紅線候選接右 5V 軌第 9 孔、黑線候選接右 GND 軌第 10 孔；黃線不得直接接 Pi。候選分壓的 D20／E20 同排、A24／C24／D24 同排；R1 跨四個排距以容納實體電阻，R2 的另一端接較近的左 GND 軌第 24 孔。電阻值與 GPIO5 腳位會在實體輸出及其他 GPIO 需求確認後才定案。流體順序候選為水箱→泵→依外殼箭頭方向的流量計→出水口，須確認接頭密合、實際流量與有無漏水，水路遠離 Pi 和麵包板。

繼電器模組的 5V 線圈不等同控制腳可直接接受 3.3V。若後續確認板上 `VCC/GND/IN` 與安全關斷邏輯，才確定控制介面。先驗證無電時 `COM↔NO` 斷開、再以無水假負載測試；泵電源不得取自 Pi 5V 腳或 MB102 軌。現有辨識程式只有 `Waiting for water stop` 模擬流程，未加入流量計讀值與繼電器出水控制。

## HTML 表現與檢查

`docs/diagrams/pi5-breadboard-lcd-pir-us100.html` 為單一 HTML，內嵌 CSS/SVG/少量 JavaScript，不依賴外部圖檔或網路。主圖依使用者給的範例畫出 Pi 5、MB102 和模組的實體外形，彩色線接到真實排針或孔位；用 LCD／PIR／US-100／YF-S401／繼電器分頁，避免多個模組的線互相遮蓋。另附 40-pin 全表、MB102 孔位地圖及逐線對照表，手機與列印都可讀。以顏色加文字區分 3.3V、5V、GND 和訊號；警示專用於 PIR 待量測與 US-100 跳帽模式。LCD 的五條高速訊號線要明確畫成繞過麵包板的直連。YF-S401 和 HW-307 擴充採另一區與`規劃／保留`標籤，不能讓讀者誤以為已接好或可以直接開泵。

使用者看過實體圖後要求逐線聚焦。保留同頁 SVG 與模組分頁；點彩線或接線名稱時，該線保持實線、加粗並移到最上層，其他線淡化，旁邊顯示 Pi 腳位、麵包板孔位或模組端。另設「顯示全部」恢復對照；手機和鍵盤可用文字按鈕操作，SVG 線也可按 Enter／空白鍵選取。流量計規劃中的 R1／R2 納入選取清單，尚未定案的繼電器頁不畫假接線。此互動只改接線圖，不改真機 GPIO 或辨識程式。

完成後以 DOM／SVG 座標檢查每條線的兩端與接點表一致，並用瀏覽器截圖檢查桌面與窄螢幕畫面沒有遮線、截字或誤把 3.3V 與 5V 電源軌畫成互通。這是**接線說明圖**，不是實體電壓或 32 MHz SPI 穩定性的驗收。

## 核對來源

- [Raspberry Pi 官方 GPIO／40-pin 腳位表](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html)：Pin 1/2/6/11/13/14/15/18/19/22/23/24 與 3.3V 邏輯限制。
- [Adafruit US-100 實物與兩種模式](https://learn.adafruit.com/ultrasonic-sonar-distance-sensors/pinouts)：Y401 字樣、五腳、3–5V、背面跳線；[Pi 接線](https://learn.adafruit.com/ultrasonic-sonar-distance-sensors/python-circuitpython) 說明 3.3V 供電的 TRIG／ECHO 模式。
- [SparkFun 麵包板內部連通說明](https://learn.sparkfun.com/tutorials/how-to-use-a-breadboard/anatomy-of-a-breadboard)：同側 A–E 或 F–J 同排互通，中央溝槽不導通；電源軌須依實物檢查是否分段。
- [SEA YF-S401 資料表](https://www.mantech.co.za/Datasheets/Products/YF-S401_SEA.pdf)：5V 供電、黃線脈波、輸出高電位與建議量測範圍；實物標籤與此版本差異仍須核對。
- [Raspberry Pi 5 RP1 GPIO 規格](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html)：輸入高電位至少 2.0V、GPIO 為 3.3V 邏輯。
- [FL-3FF 繼電器本體資料表](https://www.hwkitchen.cz/user/related_files/rele-fl-3ff-s-z-datasheet-pdf.pdf)：僅用於區分線圈與觸點；不能推論 HW-307 模組輸入電路或泵的負載適用性。
