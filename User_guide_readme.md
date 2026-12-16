# QuizMaster Pro v29

**QuizMaster Pro v29** is an offline-first desktop examination and study simulator built with Python and PyQt6. It stores all question banks, session autosaves, study lists, and exam history locally in a `data/` directory inside the application folder.

---

## 1. Installation & Launching

### Prerequisites
* **Python 3.10 or newer** (64-bit recommended; ensure **Add Python to PATH** is enabled on Windows).
* **PyQt6 (`6.6.0` or newer)** installed via `pip`.

### Setup Steps
1. Extract **`QuizMaster_Pro_v29-v3.zip`** into a permanent folder (for example, `C:\Tools\QuizMaster_Pro_v29`).
2. Open PowerShell or Command Prompt inside the extracted `QuizMaster_Pro_v29` directory and install the required dependency:
   ```powershell
   python -m pip install -r requirements.txt
   ```
3. Launch the application:
   * **Windows:** Double-click **`run_quizmaster.bat`** (if an error occurs, the console pauses and directs you to `data\crash_log.txt`).
   * **Any OS (Terminal):** Run `python main.py`.

On first startup, if your library is empty, QuizMaster Pro automatically loads a built-in sample question bank so you can explore the simulator right away.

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
* **Sidebar Footer:** Switch between **Dark Mode** and **Light Mode** (`Toggle Dark / Light`) or open **Settings**.

---

## 3. Importing, Creating & Managing Question Banks

### Ways to Add Questions
* **Import from File (`TXT`, `JSON`, or `CSV`):** Click **Import File...** on the Dashboard or Quiz Library. If a quiz with the same file path or title already exists, you can choose **Update Existing Exam (Keep Marks)** to sync changes in-place without losing your study bookmarks or streaks.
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
2. **Drill Your Study List:** Click **Take Study Exam (Marked)** in **Quiz Library** or **Study List (Hard)**.
3. **Automatic Promotion to Very Difficult:** Any question answered incorrectly during a Study List revision is automatically added to your **Very Difficult** list (and you can also mark items manually with **`V`** or via **Add Wrong to Very Difficult** on the Results screen).
4. **Auto-Graduation:** Once you answer a marked question correctly **2 times in a row** (configurable in **Settings**), it automatically graduates out of **Very Difficult** and **Study List**.
5. **Dashboard Next Best Action:** Use the three quick-launch buttons on the Dashboard to immediately **Drill Last Wrong**, **Continue Next Range** (advances automatically to the next sequential batch of questions), or drill your **Weakest Category**.

---

## 6. Reviewing Results & Customizing Settings

* **Results Filtering & Inline Fixes:** On **Last Result**, filter cards by **All**, **Correct**, **Incorrect**, **Unanswered**, **Flagged**, **Study**, or **Very Difficult**. Click **Edit** on any review card to update its prompt, answer key, or explanation directly in your saved bank.
* **Shuffled Retakes:** Click **Retake Same Questions** on **Last Result** or **Exam History** to re-test the exact same set of questions with newly randomized question order and answer choices.
* **Settings:** Open **Settings** from the bottom-left sidebar to configure default font size, default passing score, auto-graduation streak target (`1–10`), per-question pace warning threshold (`15–600s`), and custom letter-grade percentage rules.