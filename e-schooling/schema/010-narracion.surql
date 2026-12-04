-- Narration, and how a child is asked to show what they understood.
--
-- The quiz was the only answer this product had to "did it land?", and it
-- carries an assumption worth naming: that understanding shows up as choosing
-- between options. A large part of home education disagrees on purpose. The
-- Charlotte Mason approach asks the child to *tell it back* — in their own
-- words, unprompted — and treats that as the assessment. It is not a niche: it
-- is one of the most widely followed methods in this population, and it fits
-- this project's own refusal to grade better than a multiple choice does.
--
-- So it becomes a property of the child and not a setting of the platform. A
-- family teaching two children can want narration for the seven-year-old who
-- cannot write much yet and a quiz for the twelve-year-old, and neither choice
-- is the platform's to make.
--
-- The default is `quiz`, which is what every existing profile already gets. No
-- child's material changes because this column appeared.

DEFINE FIELD IF NOT EXISTS assessment ON student_profile TYPE string DEFAULT 'quiz'
    ASSERT $value IN ['quiz', 'narration', 'both'];

-- Sibling of `story_note` and `quiz_note`, and stored the same way: a note the
-- adult can read, edit and judge before the child ever sees it.
DEFINE FIELD IF NOT EXISTS narration_note ON curriculum_week TYPE option<record<note>>;
