# legacy — كود قديم مش شغال

المجلد ده فيه مسار Firestore القديم. التطبيق الحالي بيشتغل على قاعدة SQLite
المحلية (`data/wells.db`) عن طريق `store_sqlite.py` بس، ومفيش أي ملف في
التطبيق بيعمل import لأي حاجة هنا.

| الملف | إيه ده |
| --- | --- |
| `store_firestore.py` | طبقة البيانات القديمة اللي كانت بتقرا وتكتب على Firestore (كان اسمها `store.py`). محتاجة `google-cloud-firestore` ومفاتيح Firebase، والاتنين اتشالوا من المشروع. |
| `migrate_firestore.py` | سكربت ترحيل مرة واحدة من `data/wells.db` إلى Firestore (كان اسمه `migrate.py`). بيتنفذ يدويًا بس لو احتاجه حد. |

مفيش أي كود في `app.py` أو `inventory.py` أو `waitlist.py` بينده على الملفين
دول. لو حد شغّل الموقع وفي البيئة `WELLS_BACKEND=firestore`، التطبيق بيتجاهلها
ويطبع تنبيه ويكمّل على SQLite.
