# HomeCare automated tests (pytest = the Python equivalent of JUnit)

The suite replaces the old empty `tests/test_auth.py`. Every test name contains
the case ID from the Software Testing Plan, so you can copy a result straight
into your report.

## Test files by test type

| Test type | File | Cases |
| --- | --- | --- |
| Unit testing (white box) | `tests/test_unit.py` | UT-05, UT-06, UT-07, UT-08, UT-17 |
| White box, branch tests | `tests/test_whitebox.py` | WB-01 to WB-08 (no server needed) |
| Functional testing (black box) | `tests/test_api_functional.py` | FT-xx |
| Integration testing | `tests/test_integration.py` | IT-02, IT-03, IT-05, IT-07, IT-08, IT-09, IT-11 |
| Overall system testing | `tests/e2e_flow.py` (standalone script) | ST-01 full journey from doctor signup to published record |
| Regression testing | `tests/test_regression.py` | RG-01 to RG-05 |
| Retesting open defects | `tests/test_retest.py` | DEF-01, DEF-02 (marked xfail while the defects stay open) |

### Run one test type at a time (helper scripts)

From the `backend` folder, Git Bash: `./run_tests.sh <type>`

PowerShell: `.\run_tests.ps1 <type>`

Types: `unit`, `whitebox`, `functional`, `integration`, `system`, `regression`, `retest`, `all`.
The log of each run is saved in `backend/test-logs/<type>.txt`.

## 1. Before you run

1. Start the API in one VS Code terminal:

   ```bash
   cd backend
   ./venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```

   Wait for `Application startup complete` and the DB connection message.

2. Open a second VS Code terminal and run the tests.

## 2. Commands (VS Code terminal)

From the `backend` folder, in Git Bash:

```bash
./venv/Scripts/python.exe -m pytest -v
```

In PowerShell use:

```powershell
.\venv\Scripts\python.exe -m pytest -v
```

Useful subsets:

| Goal | Command |
| --- | --- |
| Unit tests only (no server needed) | `./venv/Scripts/python.exe -m pytest -v -m unit` |
| API tests only | `./venv/Scripts/python.exe -m pytest -v -m api` |
| One case | `./venv/Scripts/python.exe -m pytest -v -k FT_36` |
| Green run, without the two known defects | `./venv/Scripts/python.exe -m pytest -v -k "not FT_56 and not FT_38"` |
| Save the log as evidence | `./venv/Scripts/python.exe -m pytest -v > test-run.txt 2>&1` |

The suite uses the real Neon database and the real API. It creates its own
doctor, slots and visits, and deletes them at the end of the run.

## 3. Expected result of the full run

- 45 passed, 2 failed (last run on this build: 472 s). A slow connection to
  Neon can add a few minutes.
- FAIL 1: `test_FT_56_booking_a_time_already_passed_today_is_refused` -> DEF-01.
- FAIL 2: `test_FT_38_skipping_states_is_refused` -> DEF-02.
- Both failures are real defects in the API, not broken tests. Keep them failing
  and record them. Use the DEF-01 section below for the report's main defect;
  add DEF-02 the same way if your report needs one defect only, record DEF-01
  and mention DEF-02 as an extra finding.

## 4. The failure to record in your report (DEF-01)

| Field | Value |
| --- | --- |
| Defect ID | DEF-01 |
| Test case | FT-56 (boundary value, booking time) |
| Requirement | REQ-14 / REQ-17 |
| Severity | Major (a visit can be booked for a time that already passed) |
| Status | Open |
| Environment | Local API `127.0.0.1:8000`, Neon PostgreSQL, Windows, pytest 9.1.1 |
| Steps | 1. Sign in as a patient. 2. Book a visit with `scheduledDate` = today and `scheduledTime` = a time earlier today (UTC). |
| Expected | HTTP 400, "Please choose a date in the future." |
| Actual | HTTP 201, the visit is created and the doctor is notified. |
| Cause (from code) | `backend/app/api/patient.py` compares only the date (`scheduled_date < today_str()`), never the time on the same day. |
| Test | `backend/tests/test_open_defects.py::test_FT_56_...` |
| Evidence | Screenshot of the failing line in the pytest output + this table |

The test cancels the visit it created, so the database stays clean.

Do not change the test to make it pass. In the report write it as an open
defect, and write the retest result as FAIL until the check is added.

## 4b. Second defect found (DEF-02)

| Field | Value |
| --- | --- |
| Defect ID | DEF-02 |
| Test case | FT-38 (state transition, doctor skips states) |
| Requirement | REQ-17 |
| Severity | Major (visit can jump to completed without the visit steps) |
| Status | Open |
| Steps | 1. Doctor accepts a pending visit (confirmed). 2. Send `POST /api/v1/doctor/visits/{id}/status` with `{"status": "completed"}`. |
| Expected | HTTP 400, "Skipping states is not allowed" |
| Actual | HTTP 200, the visit becomes completed at once. |
| Cause (from code) | `backend/app/api/doctor.py` only refuses a status that is not later in the chain, so any forward jump is accepted. |
| Test | `backend/tests/test_api_functional.py::test_FT_38_skipping_states_is_refused` |

Note: after this test the created visit is already completed. The test data is
deleted at the end of the run, so the database stays consistent.

## 5. Case map (plan ID -> pytest test)

| Plan ID | Test |
| --- | --- |
| UT-05, UT-06, UT-07 | `test_unit.py::test_UT_05...`, `..._06...`, `..._07...` |
| UT-08 | `test_unit.py::test_UT_08...`, `test_UT_08b...`, `test_UT_08c...` |
| UT-17 | `test_unit.py::test_UT_17...`, `test_UT_17b...` |
| FT-04 | `test_FT_04_unverified_doctor_login_is_refused` |
| FT-06, FT-07 | `test_FT_06...`, `test_FT_07...` |
| FT-11, FT-13, FT-14, FT-15, FT-16 | `test_FT_11...` to `test_FT_16...` |
| FT-18, FT-19, FT-20, FT-21 | `test_FT_18...` to `test_FT_21...` |
| FT-22, FT-23, FT-24, FT-25, FT-26, FT-27 | `test_FT_22...` to `test_FT_27...` |
| FT-28, FT-29, FT-30, FT-31, FT-32 | `test_FT_28...` to `test_FT_32...` |
| FT-36, FT-37, FT-38 | `test_FT_36...`, `test_FT_37...`, `test_FT_38...` (FT-38 expected FAIL) |
| FT-39, FT-40, FT-41, FT-42 | `test_FT_39...` (publish + duplicate), `...FT_40...`, `...FT_42...` |
| FT-44, FT-45 | `test_FT_44...`, `test_FT_45...` |
| FT-46 | `test_FT_46_payment_initiation_requires_pawapay` (skips when no PawaPay token) |
| FT-48 | `test_FT_48_unknown_payment_callback_is_ignored` |
| FT-50, FT-51 | `test_FT_50...`, `test_FT_51...` |
| FT-52, FT-53 | `test_FT_52...`, `test_FT_53...` |
| FT-56 | `test_open_defects.py::test_FT_56...` (expected FAIL) |

Cases that stay manual (record them as executed by hand in the report):
FT-01/02/03 registration screens, FT-05 OTP screen, FT-09/10 password reset,
FT-12 onboarding form, FT-17 suspension, FT-33/34/35 doctor decline/propose,
FT-43 cross-patient record (no such endpoint), FT-47 failed payment,
FT-49 spoofed callback, FT-54 offline message, FT-55 logout.
Do not claim these as automated.

## 6. If a test cannot run

- `BLOCKED: API not reachable ...` -> the uvicorn terminal is not running, or
  it is on another port. Start it, then run again.
- `admin login failed: 404` / `patient login failed: 404` -> an old server is
  still on port 8000. Stop it (Ctrl+C in its terminal, or `netstat -ano | findstr :8000`
  to get the PID, then `taskkill /PID <pid> /F`), start uvicorn again with the
  command in section 1, and wait for `Application startup complete`.
- `admin login failed` / `patient login failed` with HTTP 401 -> the seed accounts changed.
  Run `./venv/Scripts/python.exe seed_db.py` in `backend`, then run again.
- A very slow run is the Neon database waking up; wait for it to finish.




.\run_tests.ps1 unit        # unit testing
.\run_tests.ps1 whitebox    # white box testing (no server needed)
.\run_tests.ps1 functional  # functional / black box testing
.\run_tests.ps1 integration # integration testing
.\run_tests.ps1 system      # overall system testing (end-to-end journey)
.\run_tests.ps1 regression  # regression testing
.\run_tests.ps1 retest      # retesting the two open defects
.\run_tests.ps1 all         # every type, one after the other