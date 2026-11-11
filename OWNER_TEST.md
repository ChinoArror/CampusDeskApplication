# Owner-only live verification

This file is for the real account owner. The implementation agent must not run these commands.

After reviewing the changes, use an installed Python environment with the dependencies for this copy. The normal development entry points remain `run.py` and `check.py`. To launch with your real account on your own machine:

```powershell
$env:CAMPUS_DESK_OWNER_LIVE = '1'
python -B .\english_ui\run_live.py --owner-live
Remove-Item Env:CAMPUS_DESK_OWNER_LIVE
```

The owner's live entry can read the existing MyToolbox account vault and uses the original local credential settings. Enter credentials and verification codes only in the app. The Campus Card mobile-client authorization value is supplied separately through `CAMPUS_DESK_CARD_CLIENT_AUTH`; obtain it locally from your original installation/source without printing or copying it to a shared file. The live owner should verify the service under their own account.

Start with read-only pages. Compare counts and several exact records with the official app, including original text, term, course/class ID, time and room, capacity and permission flags. Restart once and check restoration and encrypted storage. Let one configured keep-alive interval elapse and verify service readiness separately. A live enrollment-path test is an actual enrollment and requires your explicit confirmation of the exact section. Do not share screenshots containing identity, credentials or raw session artifacts.
