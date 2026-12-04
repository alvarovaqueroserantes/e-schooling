/**
 * The source of truth for every string the adult reads.
 *
 * Keys are `area.thing`. Placeholders are `{name}` and get filled by `t()`.
 * Copy rules, inherited from the product's voice: the subject is always "you",
 * the verbs are prepare / review / approve — never generate or empower, and
 * never promise magic.
 */
export const en = {
  // ---------------------------------------------------------------- common
  'app.name': 'eSchooling',
  'app.tagline': 'You decide what gets taught',
  'app.description':
    'Turn the videos, books and documents you already use into a week-by-week course, with teaching guides, stories and exercises tailored to each child. You decide what gets taught.',
  'common.loading': 'One moment…',
  'common.cancel': 'Cancel',
  'common.save': 'Save',
  'common.copy': 'Copy',
  'common.copied': 'Copied',
  'common.copiedAnnounce': 'Link copied to clipboard',
  'common.signOut': 'Sign out',
  'common.somethingWrong': 'Something went wrong.',
  'common.cannotLoad': 'Could not load',
  'common.years': '{age} years old',
  'common.noConnection': 'Cannot reach the server. Check that it is running.',

  // ------------------------------------------------------------------- nav
  'nav.sections': 'Sections',
  'nav.today': 'Today',
  'nav.subjects': 'Subjects',
  'nav.ask': 'Ask',
  'nav.children': 'Children',
  'nav.records': 'Records',
  'nav.together': 'Together',

  // --------------------------------------------------------------- landing
  'landing.signIn': 'Sign in',
  'landing.heroTitle': 'You decide what gets taught',
  'landing.heroText':
    'Pick the videos, books and documents you want your children to learn from. eSchooling turns them into a week-by-week course — with guides for you, stories and exercises for them, and the source of every claim right there to check.',
  'landing.seeHow': 'See how it works',
  'landing.stepsTitle': 'Three steps, and the last one is yours',
  'landing.step1Title': 'You bring your material',
  'landing.step1Text':
    'A whole YouTube channel, some PDFs, some books. Whatever you already use and trust. No catalog to buy, no content to pick from a list.',
  'landing.step2Title': 'You say who it is for',
  'landing.step2Text':
    "Your child's age, how they learn, what they are into, and how many weeks the course should run. Two siblings get different material from the same video.",
  'landing.step3Title': 'You review and approve',
  'landing.step3Text':
    'eSchooling drafts the syllabus week by week. You read it, change anything you are not happy with, and approve it. Nothing reaches your child before you have seen it.',
  'landing.citesTitle': 'Every claim comes with its timestamp',
  'landing.citesText1':
    'When a guide states something, it says where it came from: the exact minute of the video or the page of the document. You can check it in one click.',
  'landing.citesText2':
    'And if an idea is not supported by the material, it is flagged instead of slipping through as fact. We would rather warn you than look clever.',
  'landing.citesExample':
    'Osiris, son of Ra, gives humans civilization, including the pyramids.',
  'landing.citesQuote':
    'Osiris is a great god because he gives people civilization, which includes cities, which includes the pyramids, which includes writing.',
  'landing.citesCaption':
    'A real excerpt from a guide made from one of the videos on our test channel.',
  'landing.honestTitle': 'There is no shortage of AI tools for homeschooling',
  'landing.honestText':
    'We will not claim to be the first, because we are not. What we could not find anywhere else was this combination:',
  'landing.diff1Title': 'Your sources, not a catalog',
  'landing.diff1Text':
    'Almost every tool generates from its own library. Here you choose the material, including an entire YouTube channel.',
  'landing.diff2Title': 'A course, not a one-off worksheet',
  'landing.diff2Text':
    'Most produce a lesson or a unit. This one spreads the material across weeks, with a progression that moves from the concrete to the abstract.',
  'landing.diff3Title': 'In your own home',
  'landing.diff3Text':
    "It runs on your machine or your server. Your children's data never goes to an outside provider, and their names never reach the AI model.",
  'landing.notTitle': 'What it does not do',
  'landing.not1Strong': 'It does not replace the adult.',
  'landing.not1Text':
    'It suggests a syllabus and prepares the material; you decide what gets taught and what gets left out.',
  'landing.not2Strong': 'It does not grade.',
  'landing.not2Text':
    'Its exercises help your child check what they have understood; they are not there to score them.',
  'landing.not3Strong': 'It does not sell you content.',
  'landing.not3Text':
    'There is no library and no content subscription: you bring your own.',
  'landing.closeTitle': 'Start with the material you already have',
  'landing.closeText':
    'A channel, some PDFs, some books. In a few minutes you will have a syllabus to review.',
  'landing.builtOn': 'Built on Open Notebook, an open-source project.',

  // ---------------------------------------------------------------- signIn
  'signIn.title': 'Sign in',
  'signIn.welcome': 'Welcome back.',
  'signIn.createTitle': 'Create your account',
  'signIn.createWelcome':
    'One account per family. You manage your children\u2019s profiles from it.',
  'signIn.email': 'Email',
  'signIn.password': 'Password',
  'signIn.submit': 'Sign in',
  'signIn.submitCreate': 'Create account',
  'signIn.passwordHint': 'At least 8 characters.',
  'signIn.alreadyQuestion': 'Already have an account?',
  'signIn.firstTimeQuestion': 'First time?',
  'signIn.goSignIn': 'Sign in',
  'signIn.goCreate': 'Create one',
  'signIn.tooShort': 'The password needs at least 8 characters.',
  'signIn.retry': 'Something went wrong. Try again.',
  'signIn.forgot': 'Forgotten your password?',
  'signIn.closedHint': 'New accounts can only be created by whoever runs this installation.',
  'signIn.registerFailed':
    'That account could not be created. If you already have one, sign in instead.',

  // --------------------------------------------------------------- forgot
  'forgot.title': 'Forgotten your password?',
  'forgot.noEmail':
    'eSchooling does not send email, and it does not need to. It runs on your own computer, and you are the one sitting at it. Running a command here proves who you are better than an email that might be open in an inbox somewhere else.',
  'forgot.step1': 'Open a terminal where eSchooling is installed and run:',
  'forgot.step2':
    'It prints a link. Open it and set a new password. The link works once and expires in half an hour.',
  'forgot.warning':
    'Setting a new password signs out every device that was signed in to this account — including this one.',
  'forgot.back': 'Back to sign in',

  // ---------------------------------------------------------------- reset
  'reset.title': 'Set a new password',
  'reset.closesSessions':
    'This link works once. Using it signs out every device that was signed in to this account.',
  'reset.newPassword': 'New password',
  'reset.repeat': 'Type it again',
  'reset.submit': 'Save password',
  'reset.mismatch': 'The passwords do not match.',
  'reset.doneTitle': 'Done',
  'reset.doneText':
    'Your password has been changed and you have been signed out everywhere else. Taking you to the sign-in page.',
  'reset.expiredTitle': 'That link no longer works',
  'reset.expiredText':
    'A recovery link works once and expires after half an hour. This one has already been used, has expired, or is not a valid link.',
  'reset.howAgain': 'How to get a new one',

  // ----------------------------------------------------------------- today
  'today.title': 'Today',
  'today.subtitle': "What is ready for each child, and what is waiting on you.",
  'today.pendingTitle': 'Waiting for your review',
  'today.pendingText': 'Nothing reaches your child until you approve it.',
  'today.emptyTitle': 'Nobody to teach yet',
  'today.emptyText':
    'You need two things to start: material to teach from (some videos, some PDFs) and a profile for the child it is for. Then eSchooling drafts a syllabus for you to review.',
  'today.noSubjects':
    'No subjects yet. Once you add material and say how many weeks you want, the syllabus will show up here.',
  'today.weekLabel': 'week {n}',
  'today.progress': '{weeks} weeks · {approved} approved · {ready} with material',
  'today.progressLabel': '{ready} of {weeks} weeks with material',
  'today.pendingWeek': 'Week {n} is waiting for your review.',
  'today.allReviewed': 'All reviewed.',
  'today.onTitle': 'Today’s lessons',
  'today.onText':
    'For each subject you teach today, the next week that has not been taught yet. A week comes up when the one before it is done, not on a fixed date, so you can never fall behind.',
  'today.onEmpty':
    'Nothing is scheduled for today. Subjects show up here on the days you chose to teach them.',
  'today.resting': 'Today is a break: {name}.',
  'today.notReady': 'Its material has not been prepared yet.',
  'today.nextOn': 'Next lesson: {date}.',
  'today.everyDay': 'Every day',
  'today.pace': '{taught} weeks taught in {weeks}. At this pace you finish around {date}.',
  'today.paceUnknown':
    'Not enough has been taught yet to estimate your pace.',
  'today.paceNoEnd': '{taught} weeks taught in {weeks}.',

  // -------------------------------------------------------------- calendar
  'calendar.title': 'When you teach',
  'calendar.daysLabel': 'Days you teach this subject',
  'calendar.daysHint':
    'Leave all days unticked to have it show up every day.',
  'calendar.breaksTitle': 'Breaks',
  'calendar.breaksText':
    'Days off from teaching. They apply to every child and are left out when estimating your finish date.',
  'calendar.breakName': 'Name',
  'calendar.breakFrom': 'From',
  'calendar.breakTo': 'To',
  'calendar.addBreak': 'Add a break',
  'calendar.noBreaks': 'No breaks yet.',
  'calendar.forget': 'Remove',
  'calendar.save': 'Save',
  'calendar.saved': 'Saved.',
  'subject.looseWeeks': 'Weeks not in a unit',

  // ------------------------------------------------------- the course map
  'map.title': 'The shape of the course',
  'map.text':
    'The whole term on one page: the units, what each week is for, which weeks build on which, and what is still waiting for your approval. Nothing here is newly generated: it is your existing syllabus, drawn as a diagram.',
  'map.show': 'Show it',
  'map.hide': 'Hide it',
  'map.print': 'Open it to print',
  'map.alt': 'A diagram of the course: its units, its weeks and their dependencies.',
  'timeline.title': 'When things happened',
  'timeline.text':
    'The dated events across every source of this subject, in order. The AI model does not guess dates: an event only appears if the material gives its date, and the page counts the events that had none.',
  'timeline.build': 'Gather the dates',
  'timeline.rebuild': 'Gather them again',
  'timeline.building': 'Reading every source for dates. A minute or two.',
  'timeline.open': 'Open it to print',

  // --------------------------------------------- the sheet and the reading
  'week.sheet': 'Printable lesson sheet',
  'week.sheetHint':
    'The objective, the timed steps, the key words and the questions on one page. Citations are left out; they are for reading on screen.',
  'week.readAloud': 'Read the story aloud',
  'week.reading':
    'Recording it. This takes about a minute, and it will appear on your child’s page when it is done.',
  'week.noStory': 'There is no story yet to read aloud.',
  'week.makeActivity': 'Find a hands-on activity',
  'week.activityHint':
    'Something to do at the kitchen table, using only items that cannot burn, cut, choke or shock. The list of items is fixed, and any activity that needs something else is rejected outright rather than edited. Not every week has a suitable activity; when there is none, it tells you so instead of saving something unchecked.',
  'debate.title': 'Set up a debate',
  'debate.text':
    'Only on points this week’s guide has already marked as disputed. This does not decide what is controversial: the mark comes from the step that checks each idea against the source, so a week with nothing marked has nothing to debate.',
  'debate.none':
    'Nothing in this week’s guide is marked as disputed, so there is nothing to debate. That reflects the material; it is not an error.',
  'debate.pick': 'What to argue about',
  'debate.because': 'flagged because {reason}',
  'debate.make': 'Write the two sides',
  'debate.making': 'Writing it. A minute or two.',
  'debate.mayRefuse':
    'It may come back saying the material does not really leave this question open. That answer is kept, because it tells you something useful about your material.',
  'week.review': 'Cards to review',
  'week.reviewHint':
    'This week’s questions with their answers, and the ones from a week, two, four and eight weeks back. They come back because time has passed, not because anyone thinks they have been forgotten; nothing here measures that.',

  // --------------------------------------- what your material could become
  'suggest.title': 'What your material could become',
  'suggest.text':
    'Your material grouped by topic, so you can see what a subject would contain before you name it. Nothing is moved or copied: the name tells the syllabus builder what to pick from your material.',
  'suggest.never': 'Not checked yet.',
  'suggest.asked': 'Last checked {date}.',
  'suggest.look': 'Group my material',
  'suggest.lookAgain': 'Group it again',
  'suggest.looking': 'Reading every source and grouping them. About a minute.',
  'suggest.materials': '{n} materials',
  'suggest.groupSize': '{n} materials',
  'suggest.unnamed': 'Unnamed group',
  'suggest.unnamedHint':
    'No clear name came back for this group, so none was made up. Name it yourself.',
  'suggest.tightness': 'How closely they go together: {n}',
  'suggest.tightnessHint':
    'The average similarity between the items and the group as a whole. Lower means they are more loosely related.',
  'suggest.howMany': 'How many subjects to look for',
  'suggest.howManyHint':
    'If left empty, it decides based on how much material there is. There is no right answer; it depends on what you want to teach.',
  'suggest.use': 'Use this name',
  'quality.title': 'Quality check',
  'quality.text':
    'Counted, not judged. Each check here covers a problem that has actually happened before (a guide that stopped citing sources, an answer key in the wrong place, a quiz that was never shuffled), so this list should be short and is usually empty.',
  'quality.counts':
    '{ideas} ideas · {anchored} with a citation you can open · {unsupported} marked unsupported · {disputed} marked disputed',
  'quality.clean': 'No problems found.',
  'quality.spanish':
    '{n} week(s) still in the old language, from before the product switched to English.',
  'quality.weekLabel': 'week {n} of {subject}',
  'suggest.tooLittle':
    'Not enough material here yet to tell subjects apart.',

  // ------------------------------------------------ teaching them together
  'together.title': 'Teach them together',
  'together.subtitle':
    'One set of material, several children, one lesson, and what to expect from each child.',
  'together.emptyTitle': 'No shared material yet',
  'together.emptyText':
    'Two children can be taught together when their subjects share material. Create a subject for the second child and choose to use the first child’s material; they will then show up here.',
  'together.sharedWith': '{children} share {materials} materials in “{name}”.',
  'together.pick': 'Choose what to teach',
  'together.pickHint':
    'Anything from the material they share. Paste its ID, or pick a week from either child’s syllabus.',
  'together.who': 'Who is taking part',
  'together.objective': 'What you want out of it (optional)',
  'together.create': 'Prepare the lesson',
  'together.creating': 'Writing the guide. A couple of minutes.',
  'together.lessons': 'Lessons you have prepared',
  'together.noLessons': 'None yet.',
  'together.taughtMark': 'Taught',
  'together.notTaughtMark': 'Not recorded',
  'together.record': 'We did this',
  'together.recorded': 'Recorded for {n} children.',
  'together.recordHint':
    'Records one session for each child. Forty-five minutes with two siblings counts as forty-five minutes for each of them, not ninety for the family.',
  'together.minutes': 'Minutes (optional)',
  'together.on': 'Date',
  'together.note': 'Notes (optional)',
  'together.guideMissing':
    'The guide is still being written, or something went wrong. Check Tasks.',
  'together.childless': 'Pick at least two children.',
  'together.open': 'Open the guide',
  'together.close': 'Close',
  'subject.buildsOn': 'Builds on week {weeks}.',
  'subject.waitingOn':
    'Builds on week {weeks}, which has not been taught yet. You can still teach this one now.',
  // Monday first, matching `isoweekday()`, which is what the server stores.
  'weekday.1': 'Mon',
  'weekday.2': 'Tue',
  'weekday.3': 'Wed',
  'weekday.4': 'Thu',
  'weekday.5': 'Fri',
  'weekday.6': 'Sat',
  'weekday.7': 'Sun',

  // -------------------------------------------------------------- subjects
  'subjects.title': 'Subjects',
  'subjects.subtitle':
    'Each subject is a week-by-week syllabus, built on the material you chose.',
  'subjects.new': 'New subject',
  'subjects.emptyTitle': 'No subjects yet',
  'subjects.emptyText':
    'A subject comes from two decisions you make: what material to teach from, and for how many weeks. eSchooling then suggests an order, and you review it before your child sees anything.',
  'subjects.materials': 'Materials',
  'subjects.weeks': 'Weeks',
  'subjects.approved': 'Approved',
  'subjects.withGuide': 'With guide',
  'subjects.readyForChild': 'Ready for the child',
  'subjects.pendingWeek': 'Week {n} is waiting for your review: {objective}',

  // ------------------------------------------------------------- subjectNew
  'subjectNew.title': 'A new subject',
  'subjectNew.subtitle':
    'Two decisions: who it is for, and how long it lasts. You add the material next.',
  'subjectNew.needChildTitle': 'You need a child first',
  'subjectNew.needChildText':
    'A subject is prepared for one particular child: their age and the way they learn shape how everything is written.',
  'subjectNew.needChildLink': 'Add your child first',
  'subjectNew.who': 'Who it is for',
  'subjectNew.name': 'Subject name',
  'subjectNew.nameHint':
    'It shapes the syllabus, so the more specific the better.',
  'subjectNew.namePlaceholder': 'Ancient history and mythology',
  'subjectNew.materialFrom': 'The material',
  'subjectNew.materialFromHint':
    'Sharing material does not mean sharing the syllabus: each child gets their own, ordered for them.',
  'subjectNew.materialFromNone': 'Start from scratch; I will add it later',
  'subjectNew.materialFromOther':
    'The same as “{subject}” ({count} materials, from {child})',
  'subjectNew.weeks': 'How many weeks',
  'subjectNew.weeksHint':
    'One session per week. You can change this later by redrafting the syllabus.',
  'subjectNew.submit': 'Create and add material',

  // --------------------------------------------------------------- subject
  'subject.summary':
    'For {child}. {materials} materials · {weeks} weeks, {approved} approved and {ready} with your child’s material ready.',
  'subject.shares':
    ' It shares material with {others}: anything you add here is added there too.',
  'subject.sharesOne': '“{subject}” ({child})',
  'subject.materialsHere': '{count} materials in this subject',
  'subject.addMore': 'Add more material',
  'subject.addTitle': 'Add material',
  'subject.urlsLabel': 'Links to videos and pages',
  'subject.urlsHint':
    'One per line. A YouTube link brings in its transcript with timestamps; any other page is read as an article, keeping its headings. Either way, each citation opens at the passage it came from.',
  'subject.urlsEstimate':
    '{count} links. This will take about {minutes} minutes: they are fetched slowly so YouTube does not block your connection.',
  'subject.add': 'Add',
  'subject.sequence': 'Draft the syllabus',
  'subject.resequence': 'Redraft the syllabus',
  'subject.sequenceHint':
    'It chooses a source for each of the {weeks} weeks and puts them in order. This takes a few minutes.',
  'subject.resequenceTitle': 'Redo the syllabus?',
  'subject.resequenceAccept': 'Redo',
  'subject.resequenceText':
    'The current weeks are replaced by a new draft, and your approvals are lost. Guides, stories and quizzes already written are kept on record, but are no longer linked to a week.',
  'brief.title': 'Learning goal',
  'brief.intro':
    'Before the plan, say what this child should get out of the subject and why it matters to you. A few questions follow, and the plan is shaped to your answers and to their age instead of covering everything in the material.',
  'brief.goalLabel': 'What should they learn?',
  'brief.goalHint': 'In your own words. For example: how the pyramids were built, and why it took so long.',
  'brief.reasonLabel': 'Why does it matter to you?',
  'brief.reasonHint': 'Optional. A trip, a question they asked, an exam, a family interest.',
  'brief.ask': 'Ask me the questions',
  'brief.asking': 'Reading your goal and preparing a few questions…',
  'brief.questionsTitle': 'A few questions',
  'brief.noQuestions':
    'No questions this time. Write the brief from your goal as it is, or change the goal.',
  'brief.answerPlaceholder': 'A line is enough',
  'brief.write': 'Write the brief',
  'brief.writing': 'Writing the brief from your answers…',
  'brief.reviewTitle': 'Your learning brief',
  'brief.reviewHint':
    'Edit anything that is not right. The syllabus and every week are written towards this text.',
  'brief.saved': 'Saved.',
  'brief.restart': 'Change the goal',
  'brief.goalWas': 'Goal: {goal}',
  'brief.optional':
    'Optional: without a goal, the syllabus covers the material as before, pitched to the child’s age.',
  'subject.startWithMaterialTitle': 'Start with the material',
  'subject.startWithMaterialText':
    'A subject is built on the material you choose. Paste video links above and eSchooling will do the rest.',
  'subject.weekLabel': 'Week {n}.',
  'subject.material': 'Material: {title}',
  'subject.approvedMark': 'Approved',
  'subject.notApprovedMark': 'Not approved',
  'subject.readyMark': 'Material ready',
  'subject.notReadyMark': 'Material not prepared',
  'subject.approve': 'Approve',
  'subject.prepare': 'Prepare the material',
  'subject.approveTitle': 'Approve week {n}?',
  'subject.approveText':
    'Approving opens the gate: from here its material can be prepared and your child will see it through their link. You can unapprove later, but that does not erase what they have already read.',
  'subject.bookNotesTitle': 'Use notes about a book',
  'subject.bookNotesHint':
    'Add notes your family wrote about a book. eSchooling will use and cite only these notes; this does not add or represent the full book.',
  'subject.bookTitle': 'Book title',
  'subject.bookAuthor': 'Author (optional)',
  'subject.bookEdition': 'Edition (optional)',
  'subject.bookNotes': 'Your notes',
  'subject.bookNotesRequired': 'Required. Answers and citations will stay within this text.',
  'subject.bookNotesValidation': 'Enter a book title and at least one note.',

  // ------------------------------------------------------------------ week
  'week.title': 'Week {n}',
  'week.objective': 'Objective',
  'week.why': 'Why it comes at this point',
  'week.material': 'Material',
  'week.notApproved':
    'This week is not approved yet, so your child cannot see it.',
  'week.docs': 'Documents for this week',
  'week.guide': 'Teaching guide',
  'week.story': 'Story',
  'week.quiz': 'Quiz',
  'week.forYou': 'For you',
  'week.forChild': 'For your child',
  'week.notGenerated': 'not ready yet',
  'week.preparedOn': 'Prepared on {date}',
  'week.missingTitle': 'This document does not exist yet',
  'week.missingText':
    "A week's material is prepared once you approve it. Go back to the",
  'week.missingLink': 'list of weeks',
  'week.missingTail': 'to see which ones are ready.',

  // ------------------------------------------------------- source fit check
  'sourceFit.title': 'Do the sources support the learning goals?',
  'sourceFit.intro':
    'Each goal is checked against a passage from the material. Only goals with enough verified support enter the syllabus; the quoted location is shown so you can check it.',
  'sourceFit.status.supported': 'Supported',
  'sourceFit.status.partial': 'Partly supported · left out',
  'sourceFit.status.unsupported': 'Not supported · left out',
  'sourceFit.source': 'Source: {title}',
  'sourceFit.gapsTitle': 'Goals left out of the syllabus',
  'sourceFit.gapsNext':
    'Add material that covers these ideas or adjust the learning goal, then check the sources again.',
  'sourceFit.addMaterial': 'Add relevant material',
  'sourceFit.adjustGoal': 'Adjust the learning goal',
  'sourceFit.readingTitle': 'Reading fit by age · advisory only',
  'sourceFit.readingHint':
    'This is a rough guide to reading accessibility from the selected passages. It says nothing about whether a source is reliable.',
  'sourceFit.author': 'Author',
  'sourceFit.publisher': 'Publisher',
  'sourceFit.date': 'Publication date',
  'sourceFit.edition': 'Edition',
  'sourceFit.unknown': 'Unknown',
  'sourceFit.familyNotesLabel':
    'Family-authored notes about this book. This source is not the full book; answers and citations refer only to these notes.',
  'sourceFit.readingLevel': 'Reading fit: {level}.',
  'sourceFit.level.accessible': 'likely accessible',
  'sourceFit.level.support': 'may need an adult’s support',
  'sourceFit.level.unknown': 'unknown',
  'sourceFit.evidenceTitle': 'Why this source fits this week',

  // ------------------------------------------------------ spaced retrieval
  'spacedRecall.title': 'A short oral review',
  'spacedRecall.askAloud':
    'Ask your child about this week’s idea out loud. There is no written answer and no automatic grading.',
  'spacedRecall.useExisting':
    'Use a question from this week’s quiz or narration.',
  'spacedRecall.openQuestion': 'If neither is available, ask: “{objective}”',
  'spacedRecall.due': 'This review is ready whenever it fits your day. A late review does not hold up the next week.',
  'spacedRecall.next': 'Next review: {date}. The next week can continue as usual.',
  'spacedRecall.outcomePrompt': 'How did they recall it?',
  'spacedRecall.independent': 'They remembered it',
  'spacedRecall.prompted': 'With a hint',
  'spacedRecall.notYet': 'Not yet',
  'spacedRecall.noWrittenAnswer':
    'This is your observation only; your child does not enter an answer or receive a score.',

  // -------------------------------------------------------------- children
  'children.title': 'Children',
  'children.subtitle':
    'What eSchooling knows about each child. The better you describe them, the better the material will fit how they learn.',
  'children.add': 'Add a child',
  'children.emptyTitle': 'You have not added anyone yet',
  'children.emptyText':
    'A profile is not a form to fill in: it describes your child as a learner. What grabs their attention, where they get lost, how old they are. That is what makes a story feel written for them rather than for any child.',
  'children.linkTitle': 'Their link',
  'children.noLink':
    'No link yet, so they cannot open their material.',
  'children.createLink': 'Create their link',
  'children.linkExplain':
    'Anyone with this link can see their material, so keep it private. It gives no access to your own account, and you can change it at any time.',
  'children.rotate': 'Change the link',
  'children.revoke': 'Remove their access',
  'children.rotateTitle': 'Change the link?',
  'children.rotateAccept': 'Change',
  'children.rotateText':
    'The current address stops working the moment it changes. If your child has it open or bookmarked, you will need to give them the new one.',
  'children.delete': 'Delete {name}',
  'children.deleteTitle': 'Delete {name}?',
  'children.deleteAccept': 'Delete',
  'children.deleteOneSubject': 'their subject',
  'children.deleteNSubjects': 'their {count} subjects',
  'children.deleteText':
    'Their profile is deleted, along with {subjects} and their syllabus, and the guides, stories and quizzes written for them. This cannot be undone.',
  'children.deleteMaterialLabel':
    'Also delete their material: {count} videos and documents.',
  'children.deleteMaterialHint':
    'If you keep it, it stays stored but is no longer shown here, because its subject will be gone. If you delete it, you would have to download it all again to use it.',

  // ------------------------------------------------------------- childNew
  'childNew.title': 'A new child',
  'childNew.subtitle':
    'This is not a form to fill in: it describes your child as a learner. It sets the tone of the stories and the difficulty of the exercises.',
  'childNew.name': 'Name',
  'childNew.namePlaceholder': 'What you call them at home',
  'childNew.age': 'Age',
  'childNew.ageHint': 'It sets the vocabulary and the length of what gets prepared.',
  'childNew.description': 'How they learn',
  'childNew.descriptionHint':
    'What grabs their attention and where they get lost. This makes the biggest difference.',
  'childNew.descriptionPlaceholder':
    'Reads fluently and loves myths, but gets lost when there are too many dates',
  'childNew.interests': 'Interests',
  'childNew.interestsHint': 'Separated by commas.',
  'childNew.interestsPlaceholder': 'mythology, animals',
  'childNew.privacy':
    'Their name is never sent to an AI model; it stays on your computer, for you to see. What is sent (age, how they learn, what interests them) contains nothing that identifies them.',

  // ------------------------------------------------------------------- ask
  'ask.title': 'Ask',
  'ask.subtitle':
    'About the material you have added, and only that. Every answer shows the minute of the video it comes from.',
  'ask.yourQuestion': 'Your question',
  'ask.placeholder': 'Why did the Egyptians stop building pyramids?',
  'ask.whereToSearch': 'Where to search',
  'ask.allMaterial': 'All material',
  'ask.onlyIn': 'Only in {subject}',
  'ask.submit': 'Ask',
  'ask.working':
    'Searching your material and writing an answer. This usually takes 30 seconds to a minute.',
  'ask.emptyTitle': 'Ask anything you need to prepare a lesson',
  'ask.emptyText':
    'It does not answer from memory: it searches your videos, picks the relevant passages and answers from them. If it finds nothing to support an answer, it tells you so instead of making one up.',
  'ask.answer': 'Answer',
  'ask.sourcesTitle': 'Where this comes from',
  'ask.similarity': 'similarity {score}',
  'ask.searchedWith': 'Searched with: {terms}.',
  'ask.sourceRef': 'source ',
  'ask.madeUpOne':
    'The model cited a source that does not exist ({refs}). It has been removed from the text: what those sentences said is not backed by your material.',
  'ask.madeUpMany':
    'The model cited sources that do not exist ({refs}). They have been removed from the text: what those sentences said is not backed by your material.',

  // --------------------------------------------------------------- records
  'records.title': 'Records',
  'records.subtitle':
    'A report of what has been taught, based on the material that was actually prepared.',
  'records.emptyTitle': 'Nobody to keep records for',
  'records.emptyText':
    "The report builds itself from each child's syllabus. As soon as there is a subject with prepared weeks, it will show up here.",
  'records.pickChild': 'Choose a child',
  'records.download': 'Download the report',

  // ----------------------------------------------------------------- tasks
  'tasks.failedPrefix': 'Could not finish: ',
  'tasks.ofTotal': '{done} of {total}',
  'tasks.stop': 'Stop',
  'tasks.stopping': 'stopping',
  'tasks.stoppingWhy':
    'It stops after the current step. If that step is writing something, it may take a minute or two, and anything already finished is kept.',
  'tasks.stopped': 'Stopped.',
  'tasks.queued': 'waiting for the previous one to finish',

  // --------------------------------------------------------------- blocks
  'blocks.verifiable': 'verifiable',
  'blocks.openAtPage': 'Open the document at this page',
  'blocks.playFromHere': 'Play the recording from here',
  'blocks.openAtPassage': 'Open the page at this passage',
  'subject.folderLabel': 'Or read a folder on this machine',
  'subject.folderHint':
    'A folder synced with Drive, Dropbox or iCloud, or any other folder of material. It is safe to read it again later: files already read are recognized by their contents, even if renamed or moved, so only new files are added.',
  'subject.folderNone': 'None',
  'subject.watchAsk':
    'Keep watching it. Anything you add later is read automatically every 15 minutes. Files stored only in the cloud, not on this computer, are skipped.',
  'subject.watchingOn': 'Watching “{folder}” for new files.',
  'subject.watchingOff': 'Material was read from “{folder}” once.',
  'subject.watchedLast': 'Last checked {when}.',
  'subject.watchedNever': 'Not checked yet.',
  'subject.watchStop': 'Stop watching',
  'subject.watchStart': 'Keep watching',
  'subject.folderMissing':
    'The material folder is set to {root}, and it is not there. If it is a synced folder, it may not be mounted yet.',
  'subject.filesLabel': 'Or add documents and recordings',
  'subject.chooseFiles': 'Choose files',
  'subject.filesHint':
    'PDF, Word, EPUB, and audio or video you have recorded. A quote from a PDF carries its page and opens the document there; from a book, its chapter; from a Word file, the heading it falls under (or the paragraph number, if the document has no headings). A quote from a recording shows the minute and plays from there.',
  'subject.filesChosen': '{count} file ready · {names}',
  'subject.filesMany': '{count} files ready · {names}',
  'subject.filesAudioWait':
    'Recordings are transcribed on this computer, at roughly thirty minutes of audio per minute. Nothing is sent anywhere, and you can close the page; it keeps going.',
  'subject.filesScanWarning':
    'A scanned PDF contains only images of the text, not the text itself. Such files are marked as unreadable rather than partly loaded.',
  'subject.fileTooLarge':
    '“{name}” is {size} MB, over the {limit} MB limit for one file here. It will not be sent: split or compress it first.',
  'subject.uploadsLabel': 'Files being sent',
  'subject.uploadWaiting': 'Waiting',
  'subject.uploadSending': 'Sending… {percent}%',
  'subject.uploadSent': 'Sent',
  'subject.uploadFailed': 'Not sent: {reason}',
  'subject.uploadTooLarge': 'Not sent: over the {limit} MB limit',
  'subject.uploadsIncomplete': 'Some files were not sent. The list above says why.',
  'subject.uploadCut':
    'The connection closed before the file finished uploading. Try again in a moment.',

  'week.narration': 'Narration',
  'week.debate': 'Debate',
  'week.activity': 'Activity',
  'child.assessmentLabel': 'How they show what they understood',
  'child.assessmentQuiz': 'Questions to answer',
  'child.assessmentNarration': 'Telling it back in their own words',
  'child.assessmentBoth': 'Both',
  'child.assessmentHint':
    'Retelling asks the child to come up with the answer rather than pick it out of three options. It suits younger children and anyone who knows more than they can write down. Neither is graded.',

  // ------------------------------------------------------------- sessions
  'session.title': 'What actually happened',
  'session.none':
    'Nothing recorded yet. Your child can mark this as done from their own link, or you can record it here, including sessions that happened away from a screen.',
  'session.byChild': 'marked by {name}',
  'session.byAdult': 'recorded by you',
  'session.minutes': '{n} min',
  'session.noMinutes': 'no time recorded',
  'session.log': 'Record this session',
  'session.minutesLabel': 'Minutes',
  'session.dateLabel': 'When',
  'session.noteLabel': 'What you did (optional)',
  'session.notePlaceholder': 'A museum, a walk, a book read on the sofa…',
  'session.save': 'Record it',
  'session.remove': 'This did not happen',
  'session.taught': '{n} taught',
  'session.notTaught': 'not taught yet',
  'session.whyMinutes':
    'Time is only counted when you enter it. It is never estimated from the material: a number nobody entered would be a guess, and you may need to show this record to someone.',

  'blocks.disputed': 'disputed',
  'blocks.unsupportedStrong': 'Not supported by the material.',
  'blocks.unsupportedText': 'No passage in the source backs this idea.',
  'blocks.unsupportedScore': 'Closest match: similarity {score}.',
  'blocks.openAtMinute': 'Open the video at that minute',
  'blocks.similarity': 'similarity {score}',
} as const
