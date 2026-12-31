# Translate Vietnam

Ứng dụng Windows dịch và sửa văn bản ngay trong clipboard, chạy nền ở khay hệ thống.

- Bôi đen văn bản, nhấn nhanh `Ctrl+C` hai lần: clipboard thành bản dịch Việt – Anh, chỉ việc `Ctrl+V`.
- Bôi đen ở chỗ chỉ đọc (tin nhắn trong khung chat, trang web, PDF, tài liệu) rồi nhấn `Ctrl+C` hai lần: bản dịch hiện ngay dưới đoạn đó, như dịch vùng màn hình. Bôi đen trong ô đang gõ chữ (khung chat, ô tìm kiếm) thì chỉ dịch vào clipboard để `Ctrl+V`. Cả hai cách clipboard đều là bản dịch. Tắt ở ô *Hiện bản dịch tại chỗ khi bôi đen tin nhắn, web, PDF* trong Bảng điều khiển.
- Bôi đen đoạn văn, nhấn `Ctrl+X`: clipboard thành bản đã sửa chính tả và câu văn, `Ctrl+V` để dán lại.

Copy một lần vẫn là copy bình thường.

## Tính năng

- Chạy nền ở khay hệ thống, có Bảng điều khiển gọn (nút **Mở rộng** để hiện thêm tùy chọn).
- **Dịch khi nhấn `Ctrl+C` hai lần** (mặc định), hoặc dịch mọi lần copy, hoặc **bấm phím tự chọn** (đổi ở ô *Dịch khi*). Chọn *Bấm phím tự chọn…* rồi bấm phím muốn dùng: **một phím** (`F6`, `Caps Lock`, `Insert`, hoặc chỉ `Alt`, `Shift`, `Ctrl`) hay **nhiều phím** (`Ctrl+Alt`, `Ctrl+Q`, `Alt+D`, `Win+Shift+A`), rồi bấm **Lưu**. Phím gõ chữ (chữ, số, Space, Enter, mũi tên...) cần kèm Ctrl, Alt hoặc Win. Phím chỉ gồm phím bổ trợ (`Alt`, `Ctrl+Alt`...) thì nhấn rồi nhả nhanh, không kèm phím khác; dùng chúng cùng phím khác (`Alt+Tab`, `Ctrl+C`...) vẫn như thường. Sau đó chỉ cần bôi đen chữ rồi bấm phím đó: app tự copy và dịch, còn `Ctrl+C` lại là copy bình thường.
- **Dịch vùng màn hình bằng cách giữ `Shift`** (đổi được phím và thời gian giữ): giữ phím Shift, kéo khung quanh đoạn chữ (như công cụ chụp màn hình của Windows), bản dịch hiện ngay dưới khung. Dùng được cho mọi tài liệu, kể cả PDF không cho copy, PDF scan, ảnh.
- **Chụp màn hình và vẽ lên ảnh** (`Ctrl+Alt+D`, tự chọn phím khác được): kéo chọn vùng là ảnh đã vào clipboard (chỉ cần cắt ảnh thì dán luôn); muốn chỉ rõ thì vẽ lên ảnh với thanh công cụ như Paint của Windows: chọn vùng, cắt, xoay, lật, đổi cỡ, bút chì, đổ màu, hút màu, kính lúp, 4 loại cọ (có bút dạ quang), 24 hình (mũi tên, sao, khung chú thích...) có viền liền / đứt và tô đặc / mờ, viết chữ (chọn font, cỡ, đậm, nghiêng, gạch chân như Word), rồi nhấn `Ctrl+C` và dán thẳng vào Zalo, email. Không cần chụp rồi mở Paint.
- **Sửa chính tả, câu văn khi nhấn `Ctrl+X`** (cần API key Gemini): sửa lỗi chính tả, dấu tiếng Việt (kể cả gõ không dấu), ngữ pháp, dấu câu; viết lại câu vụng cho tự nhiên, không bay bổng; giữ nguyên ngôn ngữ, ý và giọng văn.
- Chế độ **Tự động hai chiều**: tiếng Việt → tiếng Anh, tiếng Anh và ngôn ngữ khác → tiếng Việt.
- Chế độ cố định **Sang tiếng Việt** / **Sang tiếng Anh**, và **Tắt** để copy bình thường.
- **Dịch theo lĩnh vực bằng AI Gemini** (tùy chọn): nhập API key Gemini và chọn lĩnh vực (mặc định *Kỹ thuật máy in công nghiệp*) để bản dịch dùng đúng thuật ngữ chuyên ngành. Không có key thì dùng Google Dịch.
- Tự chuyển dịch vụ: Gemini hết lượt miễn phí hoặc lỗi → Google Dịch → MyMemory.
- Gemini trả lại nguyên văn chưa dịch (cần tiếng Việt mà vẫn ra tiếng Anh, hoặc ngược lại): app gửi lại một lần với chỉ dẫn rõ hơn, vẫn chưa dịch thì chuyển sang Google Dịch.
- Dịch nhanh hơn: lúc mở app, ứng dụng kiểm tra sẵn API key và model Gemini, mở sẵn kết nối và giữ kết nối luôn mở, nên mỗi lần dịch không phải nối lại máy chủ (việc kiểm tra và giữ kết nối không tốn lượt Gemini).
- Chống chậm bất thường: Gemini thỉnh thoảng trả lời rất chậm hoặc báo bận. Khi sau khoảng 2 giây chưa có kết quả, hoặc gặp lỗi tạm thời, app gửi thêm ngay một yêu cầu song song và lấy kết quả về trước (chỉ tốn thêm lượt trong những lần chậm đó). Lỗi và lần chậm được ghi vào nhật ký (không ghi nội dung).
- **Bảo vệ dữ liệu**: không gửi đi dịch nội dung từ trình quản lý mật khẩu, chuỗi giống mật khẩu / mã token / URL / đường dẫn / email, và nội dung copy từ các app trong danh sách loại trừ.
- Icon khay hiện chế độ (`A` / `V` / `E` / `–`) và tiến độ dịch tô màu từ trên xuống; hiện 100% khi bản dịch đã vào clipboard.
- Windows 11 thường giấu icon của app mới vào mục ẩn (nút **^** cạnh đồng hồ). App tự đưa icon của mình ra khay một lần sau khi cài; sau đó nếu bạn tự giấu icon trong Settings → Personalization → Taskbar → *Other system tray icons* thì app giữ nguyên.
- Con trỏ chuột hiện vòng xoay trong lúc đang dịch / sửa chính tả, xong thì trở lại bình thường. Đổi kiểu (vòng xoay, mũi tên kèm vòng xoay, không đổi) ở Mở rộng → **Khác**. App dùng đúng bộ và cỡ con trỏ của từng máy, luôn tự trả lại con trỏ sau tối đa 60 giây, khi thoát và khi mở lại sau lần bị tắt ngang.
- Phím tắt toàn cục, đổi được trong Bảng điều khiển.
- Tự chạy cùng Windows (bật/tắt trong Bảng điều khiển), không cần quyền Administrator. Khi bật máy, app chỉ nằm ở khay, không mở Bảng điều khiển (trừ khi bật *Hiện bảng điều khiển khi khởi động*). Nếu thư mục Startup của Windows có thêm lối tắt tới app, app tự bỏ lối tắt đó để không bị mở hai lần.

## Cách dùng bản EXE

Chạy trên mọi máy Windows 10 / 11 (64-bit), không cần cài Python hay công cụ nào khác. Mỗi máy nhập API key Gemini riêng: key được mã hóa theo tài khoản Windows của máy đó, chép file cài đặt sang máy khác sẽ không mang theo key.

1. Tải `TranslateVietnam.exe` trong phần [Releases](https://github.com/tranvankha1989/Translate_EV/releases/latest).
2. Chạy file. Cửa sổ **Cài đặt** hiện ra:
   - Chọn ổ đĩa / thư mục cài đặt (mặc định `C:\Program Files\Translate Vietnam`). Cài vào Program Files thì Windows sẽ hỏi quyền quản trị khi cài và mỗi lần cập nhật; chọn thư mục khác (ví dụ `D:\Apps`) thì không hỏi.
   - Tích / bỏ tích *Tạo lối tắt ngoài Desktop*, rồi bấm **Cài đặt**.
   - Hoặc **Chạy không cài đặt** để dùng file exe trực tiếp (không hỏi lại; muốn cài sau thì vào Mở rộng → Khác → *Cài vào máy…*).
3. Ứng dụng mở ra từ thư mục đã cài, Bảng điều khiển hiện lên và chế độ Tự động đã bật sẵn. File vừa tải về có thể xóa.
4. Bôi đen văn bản, nhấn nhanh `Ctrl+C` hai lần, chờ icon ở khay hệ thống (cạnh đồng hồ) tô xanh đủ 100%, rồi `Ctrl+V`.

**Mở lại sau khi thoát:** bấm phím Windows, gõ *Translate* (lối tắt trong Start Menu), hoặc bấm lối tắt **Translate Vietnam** ngoài Desktop. Khi ứng dụng đang chạy, mở lại nó sẽ hiện Bảng điều khiển.

**Gỡ cài đặt:** Cài đặt Windows → Ứng dụng → *Translate Vietnam* → Gỡ cài đặt. Ứng dụng hỏi có xóa luôn cài đặt (API key…) hay giữ lại cho lần cài sau.

Cài không hỏi (cho quản trị viên): `TranslateVietnam.exe --install-to "D:\Apps" --no-desktop`.

## Dịch vùng màn hình bằng cách giữ Shift

1. Giữ riêng phím `Shift` khoảng nửa giây: màn hình mờ đi, con trỏ thành dấu chữ thập.
2. Kéo chuột bao quanh đoạn chữ cần dịch rồi thả. `Esc` hoặc chuột phải để hủy.
3. Khung nhỏ hiện ngay dưới vùng vừa chọn: *Đang đọc và dịch…* rồi bản dịch. Bấm **Sao chép** để lấy bản dịch; `Esc` hoặc bấm chuột ra ngoài khung để đóng. Muốn dời khung: giữ chuột ở dòng trên cùng của khung (chỗ chữ *Tiếng Việt* / *Tiếng Anh*) rồi kéo đi chỗ khác.

- Dùng được cho mọi thứ hiện trên màn hình: PDF không cho copy, PDF scan, ảnh, phần mềm, video...
- Gemini đọc chữ trong ảnh và dịch trong một lượt (cần API key Gemini). Không có key, Gemini hết lượt hoặc lỗi: bộ đọc chữ có sẵn của Windows đọc ảnh rồi Google Dịch / MyMemory dịch (chất lượng thấp hơn; Windows chỉ đọc được ngôn ngữ có gói OCR trên máy, thường là tiếng Anh).
- Chiều dịch tự nhận: tiếng Việt → tiếng Anh, ngôn ngữ khác → tiếng Việt. Dùng được cả khi đang tắt dịch clipboard. Không đụng tới clipboard.
- Gemini thỉnh thoảng chỉ đọc chữ trong ảnh mà không dịch (chữ tiếng Anh vẫn ra tiếng Anh). App tự nhận ra và dịch lại đoạn chữ đó ngay, không phải chụp lại.
- Để không bật nhầm: khung chỉ hiện khi giữ **riêng** Shift. Có bấm phím khác (gõ chữ hoa, Shift+mũi tên để bôi đen, Ctrl+Shift của bộ gõ...), bấm chuột (Shift+bấm để bôi đen) hay lăn chuột trong lúc giữ thì không hiện.
- Bật / tắt ở ô *Giữ phím để chọn vùng màn hình cần dịch* ở phần **Dịch hình ảnh** của Bảng điều khiển. Cũng ở đó: *Phím giữ* (Shift, Shift phải, Ctrl, Ctrl phải, Space, hoặc *Tùy chỉnh (tự ghi phím)…*: bấm và giữ một phím hoặc tổ hợp phím bất kỳ như `Alt`, `Ctrl+Alt`, `F8`, `Caps Lock` rồi bấm **Lưu**; mặc định Shift) và *Thời gian giữ* (0,3 – 2 giây; mặc định 0,6 giây). Muốn dùng phím tắt thay vì giữ phím: Mở rộng → **Phím tắt** → *Dịch vùng màn hình*.
- Phím giữ là Space hoặc có phím chữ / phím chức năng (ví dụ `F8`, `Ctrl+Q`) cũng như vậy: nhấn nhanh vẫn dùng phím đó bình thường (phím được gõ lúc nhả ra). Phím tự ghi có Alt hoặc Win thì nhả ra không mở menu / menu Start. Không dùng được phím Win giữ riêng.
- Chọn phím giữ là Space: app tạm giữ phím Space lại nên giữ Space không cuộn trang web / PDF và không gõ thêm dấu cách. Nhấn Space bình thường vẫn gõ dấu cách, chỉ là dấu cách hiện lúc nhả phím; gõ nhanh (phím đè nhau) vẫn đúng thứ tự. Đang nhấn Shift / Ctrl / Alt / Win thì Space đi qua bình thường (Ctrl+Space, Shift+Space...). Lưu ý: trong game hoặc phần mềm cần giữ Space (nhảy, giữ Space + kéo chuột để kéo trang), nên chọn phím giữ khác.

## Chụp màn hình và vẽ lên ảnh

Dùng khi gửi ảnh màn hình cho khách hàng, đồng nghiệp: khoanh chỗ lỗi, chỉ mũi tên vào nút cần bấm.

1. Nhấn `Ctrl+Alt+D` (hoặc chuột phải vào icon → *Chụp màn hình để vẽ*, hoặc nút **Chụp ngay** trong Bảng điều khiển): màn hình mờ đi, con trỏ thành dấu chữ thập trắng viền đen (nền tối hay sáng đều thấy rõ), kéo chuột chọn vùng cần chụp. `Esc` hoặc chuột phải để hủy. Thả chuột là **ảnh vừa cắt đã nằm trong clipboard**: chỉ cần cắt ảnh thì dán `Ctrl+V` luôn, không phải bấm gì thêm.
2. Ảnh vừa cắt hiện trong một cửa sổ gọn, nằm đúng chỗ vừa chụp. Thanh công cụ là thanh tiêu đề của cửa sổ. Ảnh nhỏ hơn thanh công cụ thì nằm giữa, có viền mảnh, phần thừa xung quanh là kính mờ (thấy lờ mờ phía sau); ảnh lớn thì lấp kín cửa sổ, không có kính mờ. Màn hình phía sau không bị phủ mờ: các app khác vẫn dùng bình thường. Thanh công cụ hai hàng, sắp như Paint của Windows:
   - **Chọn vùng** ▾ (chữ nhật hoặc tự do): kéo vùng chọn để dời (chỗ cũ tô Màu 2), `Delete` để xóa, `Ctrl+A` chọn cả ảnh.
   - **Ảnh**: **Cắt** (kéo khung vùng muốn giữ; đang có vùng chọn thì cắt theo vùng chọn), **Đổi cỡ** (theo % hoặc điểm ảnh, giữ tỉ lệ), **Xoay** ▾ (phải 90°, trái 90°, 180°), **Lật** ▾ (dọc, ngang), **Tách nền** (`B`) ▾: bấm 1 lần tự xóa nền ngoài, lỗ trống thực sự (không làm đục nét chữ mảnh) và tự dọn mẩu chữ/rác rời quanh chủ thể chính, đồng thời mở ngay **hàng công cụ Tách nền** phía dưới với *Chọn nền xóa* (xóa nhiều nền liên tiếp), *Xóa 1 vùng*, *Tẩy nền* (kéo chuột tẩy trực tiếp mảng nền sót, đổi cỡ ở Cỡ nét), *Độ nhạy* (`−` / `+`), *Cắt sát viền* trong suốt; `Esc` để đóng hàng tách nền. Ảnh đã tách nền hiện trên nền caro và chép ra clipboard ở dạng PNG trong suốt. Đang có vùng chọn thì chỉ xoay / lật vùng đó.
   - **Công cụ**: **bút chì**, **đổ màu** (tô vùng liền màu), **viết chữ**, **tẩy**, **hút màu** (lấy màu trên ảnh), **kính lúp** (bấm để phóng to, chuột phải để thu nhỏ; `Ctrl` + lăn chuột, `Ctrl+0` vừa khung; ảnh to hơn màn hình thì lăn chuột / kéo chuột giữa để xem phần khác), **di chuyển**.
   - **Cọ** ▾: cọ tròn, bút dạ quang (trong suốt, tô sáng chữ), bút thư pháp, bình phun sơn.
   - **Hình**: 14 hình hiện sẵn, ▾ mở đủ 24 hình: đường thẳng, mũi tên chỉ, đường cong (kéo đường thẳng rồi kéo thêm hai lần để uốn), chữ nhật, elip, chữ nhật bo góc, đa giác (bấm từng đỉnh, bấm đúp để khép), tam giác, tam giác vuông, thoi, ngũ giác, lục giác, 4 mũi tên khối, sao 4 / 5 / 6 cánh, khung chú thích chữ nhật / bầu dục / đám mây, trái tim, tia chớp.
   - **Viền** ▾ (nét liền, nét đứt, không viền), **Tô** ▾ (không tô, tô đặc, tô mờ vẫn thấy ảnh phía sau; tô bằng Màu 2), **Cỡ nét** ▾ (1–16 px).
   - **Màu 1** (nét, chữ) và **Màu 2** (tô): bấm ô màu rồi chọn trong bảng 12 màu, hoặc chuột phải vào bảng màu để đặt Màu 2; nút bảng pha màu để chọn màu bất kỳ, nút ⇄ đổi chỗ hai màu.
   - **Hoàn tác** (`Ctrl+Z`), **Làm lại** (`Ctrl+Y`), **Sao chép**, **Lưu**, **Đóng**.
3. Có vẽ thêm thì nhấn `Ctrl+C` (hoặc nút **Sao chép**): ảnh đã vẽ thay ảnh gốc trong clipboard, cửa sổ tự đóng. Dán bằng `Ctrl+V` vào Zalo, Messenger, Outlook, Gmail, Word, Excel...

- Giữ `Shift` khi kéo: hình vuông, hình tròn đều (mọi hình kéo khung giữ đúng tỉ lệ), đường thẳng / mũi tên / cạnh đa giác bám góc 45°.
- Kéo lố ra ngoài ảnh: nét vẽ dừng ở mép ảnh, không bị cắt cụt.
- **Chỉnh hình vừa vẽ như Paint**: vẽ xong một hình (chữ nhật, tròn, sao, mũi tên khối, khung chú thích..., đường thẳng, mũi tên chỉ) thì quanh hình có khung nét đứt và các ô tay nắm. Kéo tay nắm ở góc / cạnh để đổi kích thước (giữ `Shift` ở góc: giữ đúng tỉ lệ), kéo hai đầu đường thẳng / mũi tên để đổi hướng, độ dài; kéo bên trong khung để dời hình. Lúc này đổi màu, cỡ nét, viền, tô thì áp luôn cho hình đó; `Delete` xóa hình. Bấm ra ngoài khung (vẽ hình tiếp), đổi công cụ hoặc `Esc` là chốt hình. Mỗi lần chỉnh hoàn tác được bằng `Ctrl+Z`.
- **Mỗi hình là một lớp riêng (như layer, bản gọn)**: vẽ thêm hình khác rồi vẫn **bấm (không kéo) vào hình cũ** để chọn lại nó: khung nét đứt và tay nắm hiện ra, kéo tay nắm để đổi cỡ, kéo trong hình để dời, đổi màu / nét / viền / tô để áp cho hình đó, `Delete` để xóa. Chọn lại được cả nét cọ, bút dạ quang, đường cong, đa giác (đổi cỡ thì co giãn cả nét). `Ctrl+]` đưa hình đang chọn lên trên cùng, `Ctrl+[` xuống dưới cùng. Kéo chuột thì vẫn vẽ hình mới như thường, kể cả khi bắt đầu trên hình cũ. Con trỏ thành bàn tay khi nằm trên một hình chọn lại được. Công cụ **Di chuyển** (`V`): bấm vào hình là chọn và kéo dời luôn, kéo chỗ trống thì dời ảnh.
- **Di chuyển cửa sổ**: giữ chuột ở chỗ trống trên thanh công cụ (thanh tiêu đề) rồi kéo, như cửa sổ thường; hoặc kéo phần kính mờ, giữ chuột phải trên ảnh rồi kéo (dùng được với mọi công cụ), hoặc chọn công cụ *Di chuyển* (`V`) rồi kéo bằng chuột trái.
- **Viết chữ** (`T`): bấm vào ảnh rồi gõ ngay tại chỗ (gõ tiếng Việt bằng UniKey hay bộ gõ Windows đều được), `Enter` xuống dòng, `Esc` hoặc bấm ra chỗ khác là xong. Khi cầm công cụ chữ, thanh công cụ có thêm hàng định dạng như Word:
  - **Font**: Segoe UI, Arial, Times New Roman, Calibri, Cambria, Verdana, Consolas, Courier New (mỗi tên hiện bằng chính font đó).
  - **Cỡ chữ**: *Tự động* (mặc định) chọn cỡ vừa đủ đọc theo kích thước khung hình; chữ dài quá thì tự thu nhỏ cho lọt trong ảnh, không bị cắt ở mép. Hoặc chọn cỡ cố định 10–72 pt như Word.
  - **In đậm** (`Ctrl+B`), **nghiêng** (`Ctrl+I`), **gạch chân** (`Ctrl+U`), **gạch ngang**, **nền sau chữ** (khung nền sáng / tối tự tương phản với màu chữ, dễ đọc trên ảnh nhiều chi tiết). Màu chữ chọn ở các ô màu.
  - Bấm vào chữ đã viết để sửa (thanh công cụ hiện đúng định dạng của chữ đó), kéo để dời chỗ; bấm đúp vào chữ khi đang cầm công cụ khác cũng sửa được. `Ctrl+V` dán chữ từ clipboard.
- **Tẩy**: bấm vào nét vẽ nào (hình, nét cọ, chữ, vùng đổ màu) thì xóa nét đó; giữ chuột kéo qua để xóa nhiều nét. Con trỏ thành bàn tay khi nằm trên một nét vẽ.
- Hình vẽ, chữ và vùng đổ màu nằm riêng nên tẩy, sửa được, kể cả sau khi Cắt. Xoay, lật, đổi cỡ và dời vùng chọn thì gộp hình vào ảnh trước (vẫn hoàn tác được).
- `Ctrl+Z` / `Ctrl+Y`: hoàn tác / làm lại mọi thao tác (vẽ, tẩy, sửa chữ, cắt, xoay, đổi cỡ...); đường cong, đa giác đang vẽ dở thì `Ctrl+Z` bỏ nó. `Esc` hoặc **chụp ảnh mới**: đóng ngay không hỏi. **Bấm chuột ra ngoài cửa sổ vẽ không đóng nó**, bấm nhầm cũng không mất ảnh vừa chụp hay đã vẽ (đang gõ chữ, hình vừa vẽ còn tay nắm hoặc mở thanh Tách nền thì `Esc` lần đầu là xong thao tác đó). Nút đóng ✕ thì hỏi lại nếu ảnh đã vẽ chưa được chép hoặc lưu.
- Phím chọn nhanh: `S` chọn vùng, `C` cắt, `B` tách nền, `R` chữ nhật, `O` elip, `L` đường thẳng, `A` mũi tên, `K` đường cong, `G` đa giác, `P` cọ, `H` bút dạ quang, `N` bút chì, `F` đổ màu, `I` hút màu, `Z` kính lúp, `T` chữ, `E` tẩy, `V` di chuyển; `1`–`9` chọn màu trong bảng.
- **Lưu…** (`Ctrl+S`): lưu ảnh ra file PNG hoặc JPEG.
- Ảnh được chép đúng kích thước gốc, nét vẽ mịn. Không tốn lượt Gemini, không gửi ảnh đi đâu.
- Đổi phím chụp ở ô *Phím chụp* trong phần **Chụp màn hình và vẽ lên ảnh** của Bảng điều khiển: chọn phím có sẵn (`Ctrl+Alt+D`, `Ctrl+Alt+A`, `F7`), *Không dùng phím tắt*, hoặc *Phím tự chọn…* rồi bấm một phím hoặc nhiều phím muốn dùng (ví dụ `F6`, `Caps Lock`, `Alt`, `Ctrl+Alt+S`, `Win+Shift+A`) và bấm **Lưu**, giống cách chọn phím dịch. Phím đang bị phần mềm khác chiếm thì app báo và giữ phím cũ.
- Tổ hợp có phím `Win` mà Windows đã dùng sẵn (ví dụ `Win+Shift+A`, `Win+Shift+S` của Snipping Tool) vẫn chọn được: app nhận tổ hợp đó trước Windows (bằng hook bàn phím, chỉ so phím với tổ hợp đã chọn, không ghi lại phím nào), nên việc Windows gán cho tổ hợp đó không chạy nữa; nhả Win cũng không mở menu Start. Muốn trả lại cho Windows: chọn phím khác.

## Sửa chính tả, câu văn bằng Ctrl+X

1. Bôi đen đoạn văn cần sửa và nhấn `Ctrl+X`.
2. Chờ icon ở khay hệ thống hiện chữ **S** màu cam và tô xanh đủ 100%.
3. Nhấn `Ctrl+V` để dán bản đã sửa vào đúng chỗ cũ.

- Cần API key Gemini (xem mục *Dịch theo lĩnh vực bằng Gemini*). Mỗi lần sửa tốn 1 lượt; cắt lại đúng đoạn đó trong lúc app đang chạy thì không tốn thêm.
- Nếu chưa sửa xong hoặc không sửa được (mất mạng, hết lượt, kết quả khác bản gốc quá nhiều), `Ctrl+V` dán lại đúng đoạn bạn đã cắt, không mất chữ.
- Không sửa đoạn chỉ có một từ, nội dung riêng tư (mật khẩu, token...) và nội dung cắt từ trình soạn code, cửa sổ lệnh, Excel. Danh sách app bỏ qua đổi được ở Mở rộng → **Bảo vệ dữ liệu**.
- Bật / tắt ở phần Điều khiển, hoặc chuột phải vào icon → *Sửa chính tả khi nhấn Ctrl+X*.
- Để biết đoạn bôi đen nằm trong ô gõ chữ hay ở chỗ chỉ đọc (và vị trí của nó để đặt khung bản dịch), app hỏi UI Automation của Windows về ô đang có focus, chỉ khi bạn nhấn `Ctrl+C` hai lần. Không hỏi được thì khung hiện cạnh con trỏ chuột.
- Để nhận ra `Ctrl+X` và lúc giữ phím, app dùng Raw Input của Windows ở chế độ chỉ nghe: không chặn hay làm chậm bàn phím, chỉ ghi lại thời điểm nhấn `Ctrl+X` / `Ctrl+C` và lúc giữ / nhả phím giữ (chuột chỉ được nghe trong lúc đang giữ phím đó), không lưu phím nào khác. Tắt cả hai tính năng thì app ngừng nghe bàn phím. Khi đang dùng cửa sổ của chính app (cửa sổ vẽ, Bảng điều khiển), app tạm ngừng nghe để UniKey / EVKey bỏ dấu bình thường, chuyển sang app khác thì nghe lại.

## Điều khiển

| Thao tác | Tác dụng |
| --- | --- |
| Bấm trái vào icon | Tắt dịch / bật lại chế độ trước đó |
| Chuột phải vào icon | Chọn chế độ, mở Bảng điều khiển, Hướng dẫn, Thoát |
| `F8` | Chuyển sang chế độ Sang tiếng Việt và dịch luôn clipboard |
| `F9` | Chuyển sang chế độ Sang tiếng Anh và dịch luôn clipboard |
| `F10` | Tắt dịch / bật lại chế độ trước đó |
| Giữ `Shift` (đổi được) | Chọn vùng màn hình để dịch, bản dịch hiện ngay dưới vùng đó |
| `Ctrl+Alt+D` | Chụp vùng màn hình rồi vẽ lên ảnh như Paint; `Ctrl+C` để chép ảnh |

Các phím tắt đổi được trong Bảng điều khiển → Mở rộng → Phím tắt (bấm vào nút rồi bấm phím mới, một phím hoặc nhiều phím, giống cách chọn phím dịch; nút *Không dùng phím* để bỏ phím). Nếu phím bị phần mềm khác chiếm, ứng dụng sẽ báo để bạn đổi phím khác.

## Dịch theo lĩnh vực bằng Gemini

1. Lấy API key miễn phí tại [Google AI Studio](https://aistudio.google.com/apikey).
2. Mở Bảng điều khiển → **Mở rộng** → tab **AI Gemini**, dán API key, bấm **Kiểm tra key**.
3. Chọn **Lĩnh vực** ở phần Điều khiển (có thể tự gõ lĩnh vực khác).

Model mặc định là **Tự động (Flash-Lite mới nhất)**: app gọi `gemini-flash-lite-latest`, tên rút gọn Google luôn trỏ tới bản Flash-Lite mới nhất. Nhờ vậy app không bị hỏng khi Google ngừng một model cũ. Nếu Google bỏ tên rút gọn này, app tự dùng `gemini-3.5-flash-lite`. Có thể chọn hoặc gõ model cụ thể khác trong ô Model.

Lưu ý:

- Gói miễn phí của Gemini có giới hạn số lượt mỗi phút và mỗi ngày (xem trong Google AI Studio), tính theo project chứ không theo API key, làm mới lúc nửa đêm giờ Thái Bình Dương. Khi hết lượt, ứng dụng tự dùng Google Dịch và thử lại Gemini sau.
- Cách tiết kiệm lượt có sẵn: chỉ nhấn `Ctrl+C` hai lần mới gọi Gemini; copy lại đoạn đã dịch trong lúc app chạy không tốn lượt; đoạn dài được gửi trong một lần gọi. Số lượt đã dùng hôm nay hiện ở phần Điều khiển (chỉ lưu con số, không lưu nội dung).
- Ở gói miễn phí, Google có thể dùng nội dung gửi lên để cải thiện sản phẩm. Dùng gói trả phí nếu văn bản của bạn cần bảo mật.
- API key được lưu đã mã hóa (Windows DPAPI) trong file cài đặt, chỉ tài khoản Windows của bạn giải mã được.

## Quyền riêng tư

Khi đang bật dịch, văn bản bạn copy được gửi tới dịch vụ dịch trực tuyến (Gemini nếu có API key, Google Dịch, hoặc MyMemory khi Google bận). Ứng dụng không lưu nội dung bạn copy. Có thể chỉnh các bộ lọc trong Mở rộng → **Bảo vệ dữ liệu**.

## Cập nhật

Phiên bản đang dùng hiện ở dòng trên cùng của Bảng điều khiển (**Phiên bản x.y.z**). Ứng dụng tự kiểm tra bản mới trên [GitHub Releases](https://github.com/tranvankha1989/Translate_EV/releases) mỗi ngày; muốn kiểm tra ngay thì **bấm vào dòng phiên bản**:

- Đang là bản mới nhất: hiện thông báo *Bạn đang dùng bản mới nhất*.
- Có bản mới: dòng đó **nhấp nháy đỏ "↑ Cập nhật lên x.y.z"**. Bấm vào sẽ hiện các tính năng mới và hỏi có muốn nâng cấp không; bấm **Đồng ý** là ứng dụng tự tải, kiểm tra mã SHA-256, thay file exe và khởi động lại, tiến độ hiện ngay tại dòng phiên bản (hoặc **Để sau**).

Không cần cài git hay công cụ nào khác.

**Không cần gỡ cài đặt, cài đặt không bị mất.** Toàn bộ cài đặt — chế độ, lĩnh vực, phím tắt, API key, danh sách loại trừ — được lưu riêng trong `%APPDATA%\TranslateVietnam\config.json`, không nằm trong file exe, nên cập nhật (tự động hay thủ công) vẫn giữ nguyên mọi thứ. Chạy một file exe mới hơn bản đã cài cũng tự nâng cấp bản đã cài, không hỏi lại thư mục.

### Đang dùng bản cũ chưa có tính năng tự cập nhật

Bản cũ không tự biết có bản mới, nên cần thay file **một lần**:

1. Chuột phải vào icon ở khay hệ thống → **Thoát**.
2. Tải `TranslateVietnam.exe` mới trong [Releases](https://github.com/tranvankha1989/Translate_EV/releases/latest).
3. Chạy file mới và cài như hướng dẫn ở trên (bản cài sẽ tự nhận chế độ chạy cùng Windows). Sau đó có thể xóa file exe cũ.
4. Chạy `TranslateVietnam.exe`. Từ đây trở đi ứng dụng tự cập nhật.

Lưu ý từ bản 1.0.0: mặc định cần **nhấn nhanh `Ctrl+C` hai lần** mới dịch. Muốn dịch mỗi lần copy như bản cũ, chọn *Dịch khi: Mỗi lần copy* trong Bảng điều khiển.

## Cài đặt và nhật ký lỗi

- Cài đặt: `%APPDATA%\TranslateVietnam\config.json`.
- Nhật ký: `app.log` cạnh `TranslateVietnam.exe` (hoặc cạnh `app.py` khi chạy từ mã nguồn). Ngoài lỗi, mỗi lần dịch / sửa chính tả có một dòng `Thời gian:` ghi số ký tự, số giây và dịch vụ đã dùng (không ghi nội dung). Nếu thư mục đó không ghi được, log nằm tại `%LOCALAPPDATA%\TranslateVietnam\app.log`. File log tối đa 5 MB; khi đầy, ứng dụng tự xóa phần cũ nhất và giữ lại khoảng 2,5 MB log mới nhất.

Nếu không thấy icon, kiểm tra khu vực icon ẩn của Windows. Nếu dịch không hoạt động, kiểm tra kết nối Internet và `app.log`.

## Chạy từ mã nguồn

Yêu cầu Windows và Python 3.11 trở lên:

```bat
py -3.11 -m pip install -r requirements.txt
run.bat
```

Chạy test:

```bat
py -3.11 -m unittest discover -s tests -t .
```

## Cấu trúc thư mục

```text
Translate Vietnam/
├── app.py                  File khởi chạy (run.bat, bản exe và mục tự khởi động đều gọi file này)
├── run.bat                 Chạy app từ mã nguồn
├── requirements.txt        Thư viện cần cài
├── translate_vietnam/      Mã nguồn
│   ├── app.py              Chạy nền: icon khay, theo dõi clipboard, chế độ dịch, cài đặt, cập nhật
│   ├── panel.py            Bảng điều khiển, Hướng dẫn, Giới thiệu
│   ├── translator.py       Dịch bằng Gemini theo lĩnh vực, dự phòng Google Dịch và MyMemory
│   ├── proofreader.py      Sửa chính tả, câu văn bằng Gemini
│   ├── keywatch.py         Nhận biết phím Ctrl+X, giữ Shift
│   ├── filters.py          Bỏ qua nội dung riêng tư
│   ├── hotkeys.py          Phím tắt toàn cục
│   ├── region.py           Lớp phủ mờ để kéo chọn vùng màn hình cần dịch
│   ├── popup.py            Khung bản dịch ngay dưới vùng đã chọn
│   ├── annotate.py         Cửa sổ vẽ lên ảnh chụp kiểu Paint (chọn vùng, cắt, xoay, tách nền, cọ, hình, chữ) và chép ảnh
│   ├── bgremove.py         Tách nền ảnh thành trong suốt (tách nền ngoài, xóa toàn bộ màu nền, chấm xóa vùng, cắt sát viền)
│   ├── shapes.py           Hình học các hình vẽ: sao, mũi tên khối, khung chú thích, đường cong, nét đứt
│   ├── cursors.py          Con trỏ chữ thập trắng viền đen, thấy rõ trên lớp phủ mờ và mọi ảnh
│   ├── selection.py        Tọa độ màn hình, vị trí khung, nối dòng chữ bị ngắt
│   ├── ocr.py              Bộ đọc chữ của Windows (dự phòng khi Gemini hết lượt)
│   ├── config.py           Cài đặt người dùng, phiên bản, thông tin tác giả
│   ├── icons.py            Icon khay và icon app
│   ├── installer.py        Cài vào Windows, gỡ cài đặt
│   ├── updater.py          Tự cập nhật từ GitHub Releases
│   └── assets/             Ảnh đi kèm (mã QR Zalo)
├── tests/                  Kiểm thử tự động
└── scripts/
    ├── build_exe.bat       Build bản exe vào dist\
    └── release.bat         Phát hành bản mới lên GitHub Releases
```

## Tự build EXE

```bat
scripts\build_exe.bat
```

Script cài thư viện, chạy test, tạo icon rồi build `dist\TranslateVietnam.exe`. File tạm khi build nằm trong `build\`. Bản build là file độc lập, máy người dùng không cần cài Python.

## Phát hành bản mới (dành cho nhà phát triển)

Cần Python 3.11, git và [GitHub CLI](https://cli.github.com) đã đăng nhập (`gh auth login`) — chỉ trên máy phát hành, người dùng không cần.

1. Tăng `APP_VERSION` trong `translate_vietnam\config.py` (ví dụ `1.1.0` → `1.1.1`).
2. (Tùy chọn) Ghi nội dung thay đổi vào `release_notes.md` ở thư mục gốc; nếu không có, GitHub tự tạo ghi chú từ các commit. Nên có mục `## Có gì mới` (gạch đầu dòng `- ...`): cửa sổ cập nhật trong app hiển thị đúng mục này cho người dùng.
3. Commit thay đổi, rồi chạy `scripts\release.bat`.

Script đẩy code lên GitHub, chạy test, build exe, tạo file `TranslateVietnam.exe.sha256` và tạo bản phát hành `v<phiên bản>` kèm hai file đó. Ứng dụng của người dùng sẽ tự báo có bản mới trong vòng một ngày.

## Tác giả và liên hệ

Translate Vietnam do **Trần Văn Kha** phát triển và hỗ trợ.

Góp ý, báo lỗi hoặc cần hỗ trợ cài đặt: nhắn tin qua [Zalo](https://zaloapp.com/qr/p/376biavcj0xw), hoặc trong app bấm **Giới thiệu** (hay chuột phải vào icon → *Giới thiệu và liên hệ*) để bấm mở Zalo hoặc quét mã QR.

## Giấy phép

Bạn nên thêm giấy phép mã nguồn phù hợp trước khi công khai repository, ví dụ MIT nếu muốn cho phép cộng đồng tự do sử dụng và chỉnh sửa.
