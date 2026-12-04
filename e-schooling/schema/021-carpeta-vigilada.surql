-- Migration 021 — a subject's folder, and whether to watch it on its own.
--
-- Until now choosing a folder was a one-off action: it was scanned and
-- forgotten. For the material the family drops in there to come in on its own,
-- something has to remember which folder it was.
--
-- `folder` is relative to `ESCHOOLING_MATERIAL_ROOT` and not absolute, for the
-- same reason the root exists: an absolute path stored in the database is a path
-- the product would end up opening without anybody validating it, and it also
-- stops working the day the family moves the folder or changes machines.
--
-- `watch_folder` is separate from `folder` because “scan this once” and “keep an
-- eye on this” are two different requests, and the second one uses the GPU with
-- nobody in front of it.

DEFINE FIELD IF NOT EXISTS folder ON curriculum_unit TYPE option<string>;
DEFINE FIELD IF NOT EXISTS watch_folder ON curriculum_unit TYPE option<bool>;
-- When it was last looked at. Stored even when there was nothing new: it is the
-- difference between “nothing has come in” and “nobody has looked”.
DEFINE FIELD IF NOT EXISTS folder_scanned ON curriculum_unit TYPE option<datetime>;
