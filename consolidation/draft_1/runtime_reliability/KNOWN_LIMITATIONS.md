# Known Limitations

- Live PostgreSQL was only used for disposable test verification, not the full application stack.
- PostgreSQL missing-assistant focused verification did not terminate and is not claimed.
- Live model inference results were not used for P95/performance evidence.
- Realistic medium and large dataset E2E validation is not complete.
- Full Docker Compose stack is not running.
- Browser and Windows packaging acceptance remain outside this milestone.
- The baseline has four backend failures; only the reconciliation-related PostgreSQL failure was addressed in this milestone.
- Historical receipt files remain historical and are not overwritten.
