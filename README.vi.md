# first-principles-audit (tiếng Việt)

**Agent báo "xong rồi". Bạn đã chắc chưa?** Bộ skill này kiểm prompt, plan và mọi lời báo
"xong" bằng bằng chứng trước khi giao việc, và chặn hệ thống rule do agent tự sinh khỏi phình
to, trùng lặp hay mâu thuẫn. Bản đầy đủ bằng tiếng Anh: [README.md](README.md).

**Dành cho:** người làm việc với Claude Code, Codex, Cursor, Gemini CLI hoặc agent nào đọc được
Agent Skills. **Không dành cho:** chat thuần, không có file hay lệnh nào để kiểm.

<p align="center"><img src="docs/before-after.svg" width="760" alt="Trước: agent báo đã sửa lỗi ngày trong file export, test đã qua. Sau: verify-done tự chạy test và trả về Verdict BLOCK, kèm một test múi giờ bị lỗi và một TODO còn sót trong code."></p>

## Cài đặt

`-g` cài cho tài khoản của bạn; bỏ `-g` để chỉ cài vào project hiện tại. Thêm `--skill verify-done`
để cài một skill thay vì cả tám.

| Runtime | Cài | Gỡ |
|---|---|---|
| Claude Code | `npx skills add baductugo-bot/first-principles-audit -g -a claude-code` | `npx skills remove -g -a claude-code first-principles-audit verify-done clarify-intent grill-plan debrief-repeat first-principles-coach sprawl-gate audit-75` |
| Plugin Claude Code (có agent `fp-auditor`) | `/plugin marketplace add baductugo-bot/first-principles-audit` rồi `/plugin install first-principles-audit@first-principles-audit` | `/plugin uninstall first-principles-audit@first-principles-audit` |
| Codex | `npx skills add baductugo-bot/first-principles-audit -g -a codex` | `npx skills remove -g -a codex first-principles-audit verify-done clarify-intent grill-plan debrief-repeat first-principles-coach sprawl-gate audit-75` |
| Cursor | `npx skills add baductugo-bot/first-principles-audit -g -a cursor` | `npx skills remove -g -a cursor first-principles-audit verify-done clarify-intent grill-plan debrief-repeat first-principles-coach sprawl-gate audit-75` |
| Gemini CLI | `gemini extensions install https://github.com/baductugo-bot/first-principles-audit` | `gemini extensions uninstall first-principles-audit` |
| Offline từ bản clone (chỉ Claude Code; có agent, thêm hook tùy chọn bằng `--hook`) | `git clone https://github.com/baductugo-bot/first-principles-audit && cd first-principles-audit && ./install.sh` | `./install.sh --uninstall` |

- `npx skills add` copy file (cần Node.js), nên xoá thư mục tải về cũng không sao.
- `./install.sh` tạo symlink, nên đừng di chuyển hay xoá bản clone. Lệnh này cài cả tám skill. Nếu bản
  1.0.0 để hook ở đường dẫn cũ (`skills/first-principles-audit/scripts/repeat_intent.py`), lệnh này sửa
  mục đó trong `settings.json` và giữ một bản sao lưu cạnh file.
- Cần Python 3.9+ cho script và Bash cho `install.sh`. Bản thân skill là Markdown, chạy offline.
- `contract_check.py` nằm trong `verify-done`. Nếu chỉ cài lẻ từng skill, hãy cài thêm `verify-done` để kiểm được reply.

## Các skill

| Skill | Dùng khi | Bạn nhận được |
|---|---|---|
| `verify-done` | Agent, subagent hoặc chính bạn sắp nói "xong", "đã sửa", "test pass" | Từng claim được đối chiếu bằng chứng, một lần chạy lại độc lập, verdict có ship được không |
| `clarify-intent` | Prompt mơ hồ ("làm cho đẹp hơn") hoặc hiểu được hai cách | Mục tiêu trong một câu và tối đa một câu hỏi |
| `grill-plan` | Plan hoặc spec sắp được thực thi | Lỗ hổng theo 12 tiêu chí và cách vá 3 lỗ lớn nhất |
| `debrief-repeat` | Bạn phải nhắc lại cùng một ý, hoặc fix cứ hỏng | Lần trước bỏ sót gì, và cách làm khác đi |
| `first-principles-coach` | Bạn muốn mổ xẻ một vấn đề hay một niềm tin | Đối thoại 1–2 câu hỏi mỗi lượt, Five Whys và câu hỏi Socratic |
| `sprawl-gate` | Sắp thêm rule, skill, agent, hook, hoặc các file đang chồng chéo | Mở rộng, gộp hay tạo mới, có chỉ rõ chỗ đặt |
| `audit-75` | Muốn chấm điểm cả một quy trình | 16 tiêu chí, 4 trụ, sàn 75% và kế hoạch cho trụ yếu nhất |
| `first-principles-audit` | Chưa biết dùng skill nào | Router: chọn skill và giữ các nguyên tắc chung |

### Phối hợp với skill khác

Bộ này chuyển việc cho hai skill cài riêng: [`outcome-rubric`](https://github.com/baductugo-bot/outcome-rubric) khi cần chấm điểm các
phương án, và một skill audit UX khi cần đánh giá màn hình. Nếu thiếu, agent báo một lần rồi đề nghị quét skill trên
máy bạn hoặc tìm repo tương đương trên GitHub. Agent không tự cài gì khi bạn chưa đồng ý. Các bước nằm ở
[trang companion](skills/first-principles-audit/references/companions.md).

## Khi nào skill tự chạy

- **Tự chạy:** `grill-plan`, `verify-done`, `debrief-repeat`, `first-principles-coach`, `audit-75`,
  `sprawl-gate` và router `first-principles-audit` mô tả đúng tình huống chúng hợp, nên agent có thể tự
  gọi khi gặp tình huống đó. Dòng ngay dưới bảng Trigger rates nêu những tình huống có lần không như mong đợi.
  Nếu rule của bạn nằm rải nhiều file, hãy gõ `/sprawl-gate`; khi cần chắc chắn một việc đã xong, hãy gõ
  `/verify-done`. Tỉ lệ đo được và giới hạn của cách chấm nằm ở mục
  [Trigger rates](README.md#trigger-rates) trong README tiếng Anh.
- **Chỉ gọi theo tên:** `clarify-intent`. Khi prompt mơ hồ khớp nhiều file, Claude Code có thể tự dừng lại
  nhưng không chắc chắn: dòng "Vague prompt, several pages fit" trong bảng Trigger rates chỉ cho thấy lần đo đã lưu,
  còn CHANGELOG ghi các lần trượt ở những lần đo trước. Vì vậy skill này dùng để review prompt. Mô tả của nó cũng cho phép agent tự gọi trước khi
  giao một yêu cầu mơ hồ cho agent khác hoặc cho một lượt chạy dài không giám sát.
- **Gọi theo tên:** trong Claude Code gõ `/verify-done` (hoặc `/first-principles-audit:verify-done` khi cài
  dạng plugin). Ở runtime khác, nói "dùng grill-plan cho plan này".
- **Tắt:** nói "bỏ qua audit" cho một việc, hoặc gỡ skill bạn không cần.

## Ngôn ngữ

Skill trả lời theo ngôn ngữ bạn đang viết. Các key của khối audit (`Goal`, `Verdict`, `Use`, `Gaps`,
`Assumptions`, `Next`) giữ tiếng Anh để agent nào cũng đọc được.

## Quyền riêng tư

Không có telemetry: không phần nào gửi dữ liệu về bạn đi đâu. Nếu bạn bật hook (`./install.sh --hook`),
hook lưu phần đầu (đã cắt ngắn) của các prompt gần đây trong một file trạng thái dưới `~/.claude/state/fp-audit/`
trên máy bạn. Khi thấy bạn lặp lại yêu cầu, thông báo của hook trích 160 ký tự đầu của prompt trước, và
agent gửi thông báo đó tới model cùng với đoạn chat. Đặt `FP_AUDIT_OFF=1` để tắt hook. Hook Stop tùy chọn `./install.sh --evidence-gate` (`skills/verify-done/scripts/done_gate.py`) chặn agent kết thúc một lần khi file đổi sau lần đánh dấu kiểm tra cuối, hoặc khi `verify-done` đã chạy mà câu trả lời thiếu khối audit hợp lệ; nó không lưu trạng thái và không gửi gì đi. Hai script dùng
mạng khi chính bạn chạy chúng; [SECURITY.md](SECURITY.md) liệt kê chúng.

## Đóng góp

Đóng góp quý nhất chỉ mất 5 phút: báo khi skill audit sai hoặc bỏ sót, qua
[form audit-miss](https://github.com/baductugo-bot/first-principles-audit/issues/new?template=audit-miss.yml).
Xem thêm [CONTRIBUTING.md](CONTRIBUTING.md). Muốn fork rồi chỉnh skill theo ý mình, xem mục
[Make it yours](README.md#make-it-yours). Lỗi bảo mật thì báo riêng theo [SECURITY.md](SECURITY.md);
mọi người tham gia đều theo [code of conduct](CODE_OF_CONDUCT.md).

## Giấy phép

MIT. Xem [LICENSE](LICENSE).
