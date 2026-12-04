-- The hands-on activity: something to do with your hands, with what is at home.
--
-- A sibling of the child's other notes and, like the debate, **outside
-- `materials_for`**: it is not generated automatically with the rest. Two
-- reasons: not every week lends itself to a paper-and-string activity, and the
-- step that checks it may refuse — asking for one is the adult's decision, not
-- something automatic.
DEFINE FIELD IF NOT EXISTS activity_note ON curriculum_week TYPE option<record<note>>;
