# Independent Preservation Backup Verification

A separate read-only SHA-256 pass was run over each backup tree and compared with the existing backup manifest. Regular files were checked by both size and SHA-256; recorded links were checked for existence and link target when readable.

- Manifest rows for selected backups: 287704
- Regular files SHA-256 checked: 287704
- Hash/size mismatches or read errors: 0
- Missing paths: 0
- Extra paths: 0
- Link/other rows not fully verifiable: 0
- Detailed exceptions: `backup_hash_independent_verification.csv`
