---
name: workshop-env
description: Create or check a workshop lab's .env file without printing secrets. Use when a lab needs .env settings, when preflight reports a missing setting, or when the learner asks to set up lab configuration.
---

# Set up a lab's `.env`

Never print setting values. Report each setting only as `set` or `missing`.

1. Read the lab's `AGENTS.md` Settings section. It lists each setting name, whether
   it's secret, and where its value comes from. Use only those names.
2. If `.env` already exists in the lab folder, don't read or overwrite it. Run the
   lab's preflight instead, and fix only the settings it reports as missing. Ask the
   learner before replacing the file.
3. If `.env` doesn't exist, copy `.env.example` to `.env`.
4. For each non-secret setting that comes from azd, write the value into `.env`
   without displaying it. Pass `--cwd` with the folder that contains the learner's
   `azure.yaml` (usually their Lab 01 project).

   PowerShell:

   ```powershell
   $azdDir = "<folder with azure.yaml>"
   $names = "FOUNDRY_PROJECT_ENDPOINT", "FOUNDRY_MODEL"
   $values = @{}
   foreach ($n in $names) {
       $v = azd env get-value $n --cwd $azdDir 2>$null
       if ($LASTEXITCODE -eq 0 -and $v) { $values[$n] = $v; "${n}: set" } else { "${n}: missing" }
   }
   $lines = @(Get-Content .env | Where-Object { ($_ -split "=", 2)[0] -notin $values.Keys })
   $lines += $values.GetEnumerator() | ForEach-Object { "$($_.Key)=$($_.Value)" }
   Set-Content .env -Value $lines
   ```

   Bash:

   ```bash
   azd_dir="<folder with azure.yaml>"
   for n in FOUNDRY_PROJECT_ENDPOINT FOUNDRY_MODEL; do
     if v=$(azd env get-value "$n" --cwd "$azd_dir" 2>/dev/null) && [ -n "$v" ]; then
       grep -v "^$n=" .env > .env.tmp; printf '%s=%s\n' "$n" "$v" >> .env.tmp; mv .env.tmp .env
       echo "$n: set"
     else
       echo "$n: missing"
     fi
   done
   ```

   Replace the `<folder with azure.yaml>` placeholder with the path you found, and
   the name list with the lab's azd-sourced settings.
5. For a non-secret setting azd doesn't have, such as a model deployment name, ask the
   learner for the value or tell them where to find it in the Foundry portal, then
   write it to `.env`.
6. For a secret setting, don't handle the value. Tell the learner which line to edit
   in `.env` themselves.
7. Make sure `LAB_ID` is set to a value unique to the learner if the lab uses one. Ask
   if you're not sure.
8. Run the lab's preflight to confirm the settings work.
