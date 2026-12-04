-- Source-fit evidence kept beside the curriculum it supports.
--
-- The report remains available even when no objective has enough support to
-- sequence. A saved week may contain only a verified, local quote and mark.

DEFINE FIELD IF NOT EXISTS source_fit_gaps ON curriculum_unit TYPE array<string> DEFAULT [];
DEFINE FIELD IF NOT EXISTS source_fit_report ON curriculum_unit TYPE array<object> DEFAULT [];
DEFINE FIELD IF NOT EXISTS source_fit_reading ON curriculum_unit TYPE array<string> DEFAULT [];
DEFINE FIELD IF NOT EXISTS source_fit_checked_at ON curriculum_unit TYPE option<datetime>;

DEFINE FIELD IF NOT EXISTS source_fit_status ON curriculum_week TYPE option<string>
    ASSERT $value = NONE OR $value = 'supported';
DEFINE FIELD IF NOT EXISTS source_fit_mark ON curriculum_week TYPE option<string>;
DEFINE FIELD IF NOT EXISTS source_fit_quote ON curriculum_week TYPE option<string>;
DEFINE FIELD IF NOT EXISTS source_fit_explanation ON curriculum_week TYPE option<string>;
DEFINE FIELD IF NOT EXISTS source_reading_level ON curriculum_week TYPE option<string>
    ASSERT $value = NONE OR $value IN ['likely_accessible', 'may_need_support', 'unknown'];
DEFINE FIELD IF NOT EXISTS source_reading_explanation ON curriculum_week TYPE option<string>;
