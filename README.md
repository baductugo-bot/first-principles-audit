# first-principles-audit

Một Agent Skill (cho Claude Code và các runtime đọc `SKILL.md`) để **audit prompt, plan,
kết quả của maker/subagent, và chính hệ thống rule/skill/agent mà agent tự sinh ra**. Mọi
khẳng định đều phải qua câu hỏi *"Bạn đã chắc chưa?"*: không có bằng chứng thì chưa coi là xong.

Skill kết hợp ba nguồn:
- **Untools – First Principles** (Five Whys, 6 lens Socratic): mổ xẻ vấn đề tới sự thật gốc.
- **Audit 75%** của Jang Trịnh: 4 trụ × 4 câu, sàn 36/48 điểm, không trụ nào dưới 8/12. Câu
  tự chấm 3 điểm mà không có bằng chứng sẽ bị hạ về 1 điểm.
- **Persona coach** nói tiếng Việt kiểu bạn bè, hài khô kiểu mockumentary, không nịnh.

## Skill làm gì

| Mode | Khi nào chạy | Kết quả |
|---|---|---|
| M1 Intent | Prompt mơ hồ, nhiều nghĩa, thiếu điều kiện thành công | Viết lại mục tiêu trong 1 câu + tối đa 1 câu hỏi sắc |
| M2 Plan | Trước khi chạy một plan hoặc spec | Lỗ hổng: thiếu tiêu chí nghiệm thu, non-goals, falsifier, rollback… |
| M3 Checker | Maker hoặc subagent báo "xong" | So từng khẳng định với bằng chứng *sau thay đổi cuối*; hạ bậc nếu chỉ là lời tự báo |
| M4 Repeat | User phải nhắc lại cùng một ý định, hoặc một fix sai 2 lần | Chỉ ra điều lần trước bỏ sót + luật dừng 2 lần |
| M5 Coach | Muốn luyện tư duy First Principles | Hội thoại 5 bước, mỗi lượt 1–2 câu hỏi |
| M6 Governance | Trước khi tạo rule/skill/agent/hook mới; khi file trùng hoặc mâu thuẫn | Ontology, sprawl gate, vòng đời, quy trình refactor |
| M7 Full score | "chấm điểm", "audit-75" | Bảng 48 điểm, band, trụ yếu nhất + bài tập 7 ngày |

Mọi audit kết thúc bằng **output contract** cố định (`Verdict: PASS | GAPS | BLOCK`), để cả
người và agent đều đọc được.

### Chống "phình" hệ thống (governance)

Agent mà biến mọi bài học thành file mới thì sẽ sinh ra hàng đống rule trùng nhau, mâu thuẫn
nhau ở các path khác nhau. `references/governance.md` đưa ra các cơ chế sau:
- **Ontology 5 lớp:** Principle → Rule → Check → Capability → Memory. Mỗi artifact chỉ thuộc
  đúng 1 lớp và 1 scope.
- **Sprawl gate** trước khi lưu bất kỳ thứ gì mới. Có sẵn thì mở rộng cái cũ, chỉ tạo
  mới khi thật sự mới.
- **Ngân sách:** số dòng mỗi file, số cặp description trùng = 0.
- **Vòng đời:** `proposed → active → deprecated | merged`, có `supersedes`. Không xóa cứng,
  và rule cũ được xem xét để nghỉ hưu khi điều kiện thay đổi (second-order thinking).
- **Quy trình refactor:** chạy dry-run trước, user duyệt từng bước phá hủy, verify lại bằng
  inventory.
- `scripts/inventory.py`: quét skill, agent, CLAUDE.md, AGENTS.md và rules. Script báo trùng
  tên (bản sao giống nhau hay đã lệch), description chồng lấn, file vượt ngân sách, link hỏng,
  và có chế độ `--query` để tìm cái có sẵn trước khi tạo mới.

## Cài đặt

Qua plugin marketplace của Claude Code (cài skill + agent, **không** cài hook):

```
/plugin marketplace add baductugo-bot/first-principles-audit
/plugin install first-principles-audit@first-principles-audit
```

Hoặc clone và dùng `install.sh` (đây là kênh duy nhất cài hook):

```bash
git clone https://github.com/baductugo-bot/first-principles-audit.git
cd first-principles-audit
./install.sh            # symlink skill vào ~/.claude/skills + agent fp-auditor vào ~/.claude/agents
./install.sh --hook     # (tùy chọn) thêm hook UserPromptSubmit phát hiện prompt lặp hoặc mơ hồ
./install.sh --uninstall
```

- Các file được cài bằng symlink, nên chạy `git pull` là cập nhật. Có hỗ trợ `CLAUDE_CONFIG_DIR`
  (ví dụ profile riêng của một launcher).
- Skill đặt ở thư mục global, nên mọi project và mọi subagent đều dùng
  được.
- Với runtime khác (Codex, Gemini CLI, Cursor), trỏ hoặc copy thư mục
  `skills/first-principles-audit` vào thư mục skill của runtime đó.

### Hook phát hiện prompt lặp (tùy chọn)

`scripts/repeat_intent.py` so prompt mới với các prompt gần đây trong cùng thư mục (độ giống
token ≥ 0.55, trong cửa sổ 6 giờ). Hook cũng bắt các cụm như "vẫn sai", "làm lại", "again",
và các prompt ngắn mơ hồ. Khi phát hiện, nó chèn một ghi chú để Claude chạy M4 hoặc M1.
- Hook không bao giờ chặn prompt.
- State lưu cục bộ ở `~/.claude/state/fp-audit/`, không gửi đi đâu.
- Tắt tạm bằng `FP_AUDIT_OFF=1`.
- Chỉnh ngưỡng bằng `FP_AUDIT_SIM` và `FP_AUDIT_WINDOW_H`.

## Dùng

- Gõ tự nhiên: "audit prompt này", "debrief", "plan này có lỗ hổng gì", "chấm điểm audit-75",
  "dọn skill trùng", "luyện first principles"…
- Gọi checker độc lập: nhờ Claude dispatch subagent `fp-auditor`, đưa nó mục tiêu, các khẳng
  định và đường dẫn. Đừng đưa nó kết luận của bạn.
- Quét governance:
  ```bash
  python3 ~/.claude/skills/first-principles-audit/scripts/inventory.py ~/.claude/skills ~/.claude/agents
  python3 ~/.claude/skills/first-principles-audit/scripts/inventory.py --query "review UI accessibility"
  ```

## Registry: mỗi file có mục đích, chủ sở hữu và kênh giao tiếp

`registry.json` khai báo mọi file trong repo kèm contract của nó, và các fact chuẩn (một nguồn,
các mirror được phép). `scripts/registry_check.py` kiểm contract đó trong `tests/run.sh` và CI.
Định nghĩa contract và các rule nằm ở `references/governance.md` §9; README không chép lại.

## Kiểm thử

```bash
bash tests/run.sh   # self-test của inventory, hook, frontmatter + registry_check.py trên chính repo này
```

## Cấu trúc

```
skills/first-principles-audit/
  SKILL.md                    # router: chọn mode, nguyên tắc, output contract
  references/modes.md         # M1–M4
  references/rubric-75.md     # 4 trụ × 4 check, sàn 75%, luật chống ảo giác
  references/coach-mode.md    # M5 coach First Principles
  references/governance.md    # M6 ontology, sprawl gate, lifecycle, refactor
  scripts/inventory.py        # quét governance (chỉ đọc)
  scripts/repeat_intent.py    # hook UserPromptSubmit (tùy chọn)
  scripts/registry_check.py   # kiểm tra registry.json của một repo (chỉ đọc)
  scripts/contract_check.py   # kiểm tra câu trả lời audit của agent theo output contract
agents/fp-auditor.md          # subagent Checker chỉ đọc, clean context
registry.json                 # sổ đăng ký: mục đích, chủ sở hữu, fact chuẩn của mọi file
.claude-plugin/               # plugin.json + marketplace.json
install.sh · tests/run.sh · CONTRIBUTING.md · .github/workflows/test.yml
```

## Ghi công

- Khung First Principles, Five Whys, Socratic questioning: [Untools](https://untools.co/first-principles).
- Bộ 4 trụ, 16 câu, ngưỡng 75% và luật chống ảo giác được chuyển thể từ
  [Tự kiểm định: Bạn còn cách sàn 75% bao xa?](https://jangtrinh.github.io/audit-75/) của Jang Trịnh.
- Nguyên tắc "ghi chú và comment là lời khẳng định, không phải bằng chứng", ưu tiên cơ chế máy
  thay cho văn bản, ngoại lệ có hạn và người duyệt: tham khảo
  [pstack](https://github.com/cursor/plugins/tree/main/pstack) của Lauren Tan (MIT), các skill
  `no-comments`, `no-prose`, `correct`, `principle-encode-lessons-in-structure`. Chỉ mượn ý, không chép nội dung.
- Giọng hài khô lấy cảm hứng từ thể loại mockumentary *Cunk on Earth*. Skill chỉ mượn phong
  cách, không dùng nhân vật hay nội dung của chương trình.

MIT License — xem `LICENSE`.
