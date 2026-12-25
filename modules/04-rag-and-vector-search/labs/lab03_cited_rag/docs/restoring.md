# Restoring files

## A single file

Open the Restore tab, pick a date, select the file and press Restore. The original on your disk is
kept unless you tick Overwrite.

## A whole computer

Create a recovery drive from the Tools menu, start the computer from it and sign in. The drive must
hold at least 8 GB. You need your recovery key.

```bash
# Check the drive before you rely on it
larkspur recovery verify /dev/sdb
```

## Deleted files

Files you delete from your computer stay in the backup for as long as your plan keeps history, then
disappear for good.
