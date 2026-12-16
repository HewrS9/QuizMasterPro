# QuizMaster Pro (v31.6)

**QuizMaster Pro v31.6** is an offline-first desktop examination and study simulator built with **Python 3.10+** and **PyQt6**. It stores all question banks, session autosaves, study lists, and exam history locally in a `data/` directory inside the application folder.

---

## 1. Installation & Launching

### Prerequisites
* **Python 3.10 or newer** (64-bit recommended; ensure **Add Python to PATH** is enabled on Windows).
* **PyQt6 (`6.6.0` or newer)** installed via `pip`.

### Setup Steps
1. Clone or download this repository into a local folder (for example, `C:\Tools\QuizMaster_Pro_v31.6`).
2. Open PowerShell or a terminal inside the `QuizMaster_Pro_v31.6` directory and install the required dependency:
   ```bash
   python -m pip install -r requirements.txt
   ```
3. Launch the application:
   * **Windows (No Terminal Window):** Double-click **`QuizMaster_Pro.pyw`** (opens directly via `pythonw.exe` with no console window; ideal for Desktop or Start Menu shortcuts) or double-click **`run_quizmaster.bat`** (launches in the background and closes the console immediately).
   * **Any OS (Terminal):** Run `python main.py` (or `pythonw QuizMaster_Pro.pyw` on Windows).

On first startup, if your library is empty, QuizMaster Pro automatically loads the built-in sample question bank from `sample_data/sample_questions.txt` so you can explore the simulator right away.

---

## 2. Workspace Navigation

Use the left sidebar to switch between the seven core modules:

* **Dashboard:** Displays library KPIs, an unfinished-session resume banner, **Next Best Action** one-click drills, and your 10 most recent exam attempts.
* **Quiz Library:** Central repository to import, paste, create, edit, sync from file, merge/deduplicate, export, or launch exams.
* **Study List (Hard):** Dedicated queue of difficult questions bookmarked during practice or review (`S`), searchable by keyword and filterable by quiz.
* **Very Difficult:** High-priority remediation list (`V`) for questions missed during Study List revisions or manually flagged as very difficult.
* **Active Exam:** The exam runner workspace with countdown timer, per-question pacing indicator, question navigator grid, and inline editor.
* **Last Result:** Detailed post-exam breakdown with one-click status/tag filters, inline question editing, and shuffled retakes.
* **Exam History:** Full archive of completed attempts with report inspection and one-click retakes.
* **Sidebar Footer:** Switch between **Dark Mode** and **Light Mode** (`Toggle Dark / Light`) or open **Settings**. Settings includes an **About** tab with creator and personal-use information.

---

## 3. Importing, Creating & Managing Question Banks

### Ways to Add Questions
* **Import from File (`TXT`, `JSON`, or `CSV`):** Click **Import File...** on the Dashboard or Quiz Library (try importing `sample_data/sample_questions.txt`). If a quiz with the same file path or title already exists, you can choose **Update Existing Exam (Keep Marks)** to sync changes in-place without losing your study bookmarks or streaks.
* **Paste from Clipboard (`Ctrl+V`):** Copy `{QB}`-formatted question blocks to your clipboard, navigate to **Dashboard** or **Quiz Library**, and press **`Ctrl+V`** (or click **Paste Clipboard (`{QB}`)**). You can import into a new quiz or append to an existing quiz with automatic duplicate skipping.
* **Create Manually (`+ Create Quiz`):** Build a bank from scratch or add individual questions via **Edit / Add Questions**.

### Maintaining & Merging Banks
* **Update from File (`Update from File...`):** Reload an edited `.txt`, `.json`, or `.csv` file into an existing quiz. Added, modified, and removed questions are synced while preserving your existing **Study List**, **Very Difficult**, and **Correct Streak** states.
* **Merge / Deduplicate (`Merge / Deduplicate...`):** Combine two question banks (from your Library or an external file), automatically skip exact duplicates, inspect conflicting answer keys side-by-side, and choose which answer to keep.

### `{QB}` Text File Format
QuizMaster Pro preserves multi-line code blocks, formatted tables, and tab indentation verbatim. Separate each question block with `{QB}` on its own line:

```text
Q: Review the following Python function:

def calculate_total(items):
    subtotal = sum(price for _, price in items)
    return round(subtotal * 1.10, 2)

What does calculate_total([("Book", 20.0), ("Pen", 5.0)]) return?
TYPE: single
CATEGORY: Python Basics
DIFFICULTY: Easy
A) 25.0
B) 27.5
C) 27.50
D) TypeError
ANSWER: B
EXPLANATION:
The sum of the item prices is 25.0. Multiplying by 1.10 gives 27.5, and round(27.5, 2) returns the float 27.5.
{QB}
```

* **`TYPE:`** Use `single` (radio buttons) or `multiple` (checkboxes; separate multiple answers with commas, e.g., `ANSWER: A, D`).
* **Choices:** Supports options `A)` through `H)`.

---

## 4. Configuring & Taking an Exam

Select a quiz in **Quiz Library** and click **Take Exam** (or double-click the quiz row) to open the launch configuration dialog:

1. **Session Mode:**
   * **Practice Mode:** Reveals **Check Answer** so you can verify your selection and read the explanation immediately on each question.
   * **Timed Exam Simulation:** Hides answers and explanations until you submit the exam.
2. **Scope & Randomization:** Filter by **Category**, **Difficulty**, **Question Range (`From` / `To`)** (such as `Q1` to `Q50`), and **Question Count**, and toggle shuffling for question order and answer choices.
3. **Timing & Readability:** Customize **Time Limit (mins)**, **Passing Score (%)**, and **Exam Font Size (`9–26 pt`)** with a live preview.
4. Click **Launch Exam**.

### Keyboard Shortcuts During an Active Exam

| Key | Action |
| :--- | :--- |
| **`1`–`8`** or **`A`–`H`** | Select or toggle answer choice A through H |
| **`Enter` / `Return`** | Check answer (Practice Mode), advance to next question, or submit on the final question |
| **`Left` / `Right` Arrow** | Move to the previous or next question |
| **`E`** | Open **Quick-Edit** to fix the active question's text, choices, answer key, or explanation |
| **`S`** | Toggle **Study List (Hard)** bookmark on the current question |
| **`V`** | Toggle **Very Difficult** bookmark on the current question |
| **`F`** | Flag or unflag the current question in the navigator sidebar |

### Pacing & Session Autosave
* **Global & Per-Question Timers:** The top bar tracks overall remaining time (`Time Left: MM:SS`) alongside time spent on the active question (`Q Time: MM:SS`). The per-question badge turns **amber** when exceeding your target pace (default `90s`) and **red** at `1.5x` target pace (`135s`).
* **Save & Exit:** Click **End / Quit Exam** and select **Save & Exit (Resume Later)** to pause an exam at any time and resume it from the Dashboard banner.

---

## 5. Smart Revision & Auto-Graduation Workflow

1. **Mark Difficult Questions (`S`):** Bookmark challenging questions during any exam or from the **Last Result** review cards.
2. **Drill Your Study List (Single or Multi-Bank Study Quiz):** Click **Take Study Exam (Marked)** for a single bank, or click **Study Quiz (Multi-Bank)...** / **Study Quiz (Select Banks)...** (or Ctrl/Shift-select multiple banks in **Quiz Library**) to combine all **For Study** questions across multiple question banks into one unified quiz session.
3. **Automatic Promotion to Very Difficult:** Any question answered incorrectly during a Study List revision is automatically added to your **Very Difficult** list (and you can also mark items manually with **`V`** or via **Add Wrong to Very Difficult** on the Results screen).
4. **Manual Control Over Study Marks:** Questions marked **For Study (`S`)** stay in your Study List across Study Exams until you manually remove them (individually via **`S`** / **Remove Selected from Study List**, or all at once for a specific bank via **Clear Study Marks...** / **Remove All Study Marks in Bank...**).
5. **Dashboard Next Best Action:** Use the three quick-launch buttons on the Dashboard to immediately **Drill Last Wrong**, **Continue Next Range** (advances automatically to the next sequential batch of questions), or drill your **Weakest Category**.

---

## 6. Reviewing Results & Customizing Settings

* **Results Filtering & Inline Fixes:** On **Last Result**, filter cards by **All**, **Correct**, **Incorrect**, **Unanswered**, **Flagged**, **Study**, or **Very Difficult**. Click **Edit** on any review card to update its prompt, answer key, or explanation directly in your saved bank.
* **Shuffled Retakes:** Click **Retake Same Questions** on **Last Result** or **Exam History** to re-test the exact same set of questions with newly randomized question order and answer choices.
* **Settings:** Open **Settings** from the bottom-left sidebar to configure default font size, default passing score, auto-graduation streak target (`1–10`), per-question pace warning threshold (`15–600s`), and custom letter-grade percentage rules.


## 7. About & Usage Notice

QuizMaster Pro is created by **Hewr Abbas** and is free for personal study and examination practice. You may not resell the application, repackage it, or distribute it as a paid product. This notice is also available from **Settings → About** in the application.

The interface uses a restrained Liquid Glass-inspired visual treatment, with translucent-looking surfaces and fine highlights. On supported Windows 11 systems, the app also requests the native Mica backdrop; other platforms use the stylesheet fallback.


## Performance improvements in v31.6

- Full dashboard/library/study/history refreshes now reuse one in-memory quiz and history snapshot instead of repeatedly loading the same JSON files.
- Library, Study List, and Very Difficult searches are debounced so typing does not trigger a full disk-backed table rebuild for every keystroke.
- Large table and review-card updates temporarily suspend widget repaints to reduce redraw overhead.
- Exam question outcomes and bulk study/Very Difficult mark changes are saved in batches, so each affected question bank is written once per operation rather than once per question.
- Exam question navigator buttons update styles and tooltips only when their state changes; question preview snippets are cached, and filtered tile grids are relaid out only when the visible-question set changes.

