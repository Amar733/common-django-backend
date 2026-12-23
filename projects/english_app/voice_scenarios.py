VOICE_SCENARIOS = [
    {
        'slug': 'introducing-yourself',
        'title': 'Introducing Yourself',
        'level': 'beginner',
        'description': 'Meet a friendly new teammate and share your name, city, and hobby.',
        'ai_role': 'New Colleague',
        'user_role': 'Yourself',
        'starter_message': 'Hi! Welcome to the team. I am Alex. What is your name?',
        'goals': [
            'Say your name clearly',
            'Share where you live or work',
            'Mention one hobby you enjoy',
        ],
        'goal_keywords': [
            ['name is', 'i am', "i'm"],
            ['live in', 'from', 'work at', 'work as', 'work in'],
            ['like', 'love', 'enjoy', 'hobby', 'free time'],
        ],
        'useful_phrases': [
            'My name is...',
            'I live in...',
            'In my free time, I enjoy...',
        ],
        'follow_ups': [
            'Nice to meet you! Where are you from, or which city do you live in?',
            'That sounds wonderful! What do you usually do for work or study?',
            'Great! What do you enjoy doing in your free time?',
            'It was lovely chatting with you! Try asking me one question back to keep the conversation going.',
        ],
    },
    {
        'slug': 'ordering-at-cafe',
        'title': 'Ordering at a Café',
        'level': 'beginner',
        'description': 'Order a drink and snack politely, choose size, and ask for the bill.',
        'ai_role': 'Café Barista',
        'user_role': 'Customer',
        'starter_message': 'Good morning! What can I get for you today?',
        'goals': [
            'Order politely with please or would like',
            'Choose a size or drink detail',
            'Say for here or to go',
        ],
        'goal_keywords': [
            ['please', 'would like', "i'd like", 'can i have', 'could i have'],
            ['small', 'medium', 'large', 'hot', 'iced', 'latte', 'tea', 'coffee'],
            ['for here', 'to go', 'takeaway'],
        ],
        'useful_phrases': [
            'Could I have a medium coffee, please?',
            'To go, please.',
            'How much is that?',
        ],
        'follow_ups': [
            'Sure! Would you like that small, medium, or large?',
            'Got it. Is that for here or to go?',
            'Would you like to add a sandwich or pastry with that?',
            'That comes to 250 rupees. Would you like to pay by card or cash?',
        ],
    },
    {
        'slug': 'asking-directions',
        'title': 'Asking for Directions',
        'level': 'beginner',
        'description': 'Politely ask how to reach the nearest metro station or pharmacy.',
        'ai_role': 'Local Commuter',
        'user_role': 'Visitor',
        'starter_message': 'Hello! You look a bit lost. Can I help you find somewhere?',
        'goals': [
            'Start politely with excuse me or thank you',
            'Name the place you want to reach',
            'Confirm distance or a turn',
        ],
        'goal_keywords': [
            ['excuse me', 'please', 'thank you', 'thanks'],
            ['station', 'metro', 'bank', 'pharmacy', 'hospital', 'exit', 'market'],
            ['straight', 'left', 'right', 'minutes', 'far', 'near', 'blocks'],
        ],
        'useful_phrases': [
            'Excuse me, how do I get to the metro station?',
            'Is it far from here?',
            'So I turn right at the light?',
        ],
        'follow_ups': [
            'Yes, it is close! Go straight for two blocks. Are you walking or taking a cab?',
            'At the traffic light, turn right and you will see the sign on your left.',
            'It takes about five minutes on foot. Do you want me to repeat any part?',
            'Happy to help! Have a safe trip.',
        ],
    },
    {
        'slug': 'job-interview-intro',
        'title': 'Job Interview Intro',
        'level': 'medium',
        'description': 'Answer "Tell me about yourself" with experience, strength, and motivation.',
        'ai_role': 'Hiring Manager',
        'user_role': 'Candidate',
        'starter_message': 'Thanks for joining us today. To start off, could you tell me a little about yourself?',
        'goals': [
            'Summarize your current role or background',
            'Share one concrete skill or achievement',
            'Explain why this role interests you',
        ],
        'goal_keywords': [
            ['experience', 'currently', 'background', 'years', 'working as', 'studied'],
            ['built', 'led', 'improved', 'managed', 'strong at', 'skill', 'project'],
            ['interested', 'excited', 'role', 'opportunity', 'because', 'company'],
        ],
        'useful_phrases': [
            'I currently work as...',
            'In my last project, I helped...',
            'I am excited about this role because...',
        ],
        'follow_ups': [
            'That is a clear summary. Could you share one project you are especially proud of?',
            'Great example! What specific challenge did you solve there?',
            'Thanks for sharing that. Why are you interested in joining our team right now?',
            'You explained your motivation well. Do you have any questions for me about the role?',
        ],
    },
    {
        'slug': 'hotel-check-in',
        'title': 'Hotel Check-In',
        'level': 'medium',
        'description': 'Check into a hotel, confirm your booking, and ask about breakfast or Wi-Fi.',
        'ai_role': 'Front-Desk Receptionist',
        'user_role': 'Guest',
        'starter_message': 'Good evening and welcome to Grandview Hotel! How may I assist you?',
        'goals': [
            'Confirm your reservation clearly',
            'Ask about breakfast, Wi-Fi, or checkout',
            'Use a polite request phrase',
        ],
        'goal_keywords': [
            ['reservation', 'booking', 'booked', 'under the name'],
            ['breakfast', 'wifi', 'wi-fi', 'checkout', 'check-out', 'towel', 'key'],
            ['could you', 'would it be possible', 'please', 'may i'],
        ],
        'useful_phrases': [
            'I have a reservation under...',
            'Is breakfast included in the rate?',
            'Could you share the Wi-Fi password?',
        ],
        'follow_ups': [
            'I found your reservation for two nights. May I confirm whether you prefer a quiet high-floor room?',
            'Your room is ready on the fifth floor. Breakfast is served from 7 to 10 AM.',
            'Of course—here is the Wi-Fi card. Is there anything else you might need, like a late checkout?',
            'Wonderful! Enjoy your stay, and feel free to call reception anytime.',
        ],
    },
    {
        'slug': 'daily-team-standup',
        'title': 'Daily Team Standup',
        'level': 'medium',
        'description': 'Give a crisp progress update covering yesterday, today, and blockers.',
        'ai_role': 'Tech Lead',
        'user_role': 'Team Member',
        'starter_message': 'Morning everyone! Let us kick off standup. What did you finish yesterday, and what is up next?',
        'goals': [
            'Report what you completed yesterday',
            'State today’s main priority',
            'Mention any blocker or timeline',
        ],
        'goal_keywords': [
            ['yesterday', 'finished', 'completed', 'wrapped up', 'worked on'],
            ['today', 'next', 'going to', 'plan to', 'focus'],
            ['blocker', 'blocked', 'no blockers', 'waiting', 'by evening', 'by noon'],
        ],
        'useful_phrases': [
            'Yesterday I finished...',
            'Today I am focusing on...',
            'No blockers right now, though I am waiting on...',
        ],
        'follow_ups': [
            'Nice progress! What is your top priority for today?',
            'Got it. Are there any blockers or dependencies we should unblock after this call?',
            'When do you think that will be ready for review?',
            'Thanks for the crisp update. I will follow up on Slack if anything shifts.',
        ],
    },
    {
        'slug': 'pitching-proposal',
        'title': 'Pitching a Proposal',
        'level': 'expert',
        'description': 'Present a recommendation with evidence, risk mitigation, and a clear ask.',
        'ai_role': 'VP of Product',
        'user_role': 'Project Lead',
        'starter_message': 'We have five minutes before the next review. Give me the bottom line—what are you recommending?',
        'goals': [
            'Lead with a clear recommendation (BLUF)',
            'Cite evidence, data, or expected impact',
            'Include a caveat or bounded next step',
        ],
        'goal_keywords': [
            ['recommend', 'propose', 'bottom line', 'suggest', 'should'],
            ['data', 'percent', '%', 'pilot', 'evidence', 'metric', 'retention', 'cost'],
            ['risk', 'test', 'phase', 'pilot', 'however', 'provided', 'timeline'],
        ],
        'useful_phrases': [
            'We recommend proceeding with phase one because...',
            'Pilot data suggests a meaningful lift in...',
            'To mitigate risk, we propose a two-week test.',
        ],
        'follow_ups': [
            'Sharp opening. What evidence gives you confidence the upside justifies the cost?',
            'Fair point. What is the biggest execution risk if we greenlight this next week?',
            'If I push back on the timeline, what smaller test could validate the core assumption faster?',
            'Compelling framing. Summarize your exact ask for budget or headcount so we can decide.',
        ],
    },
    {
        'slug': 'negotiating-deadlines',
        'title': 'Negotiating Deadlines',
        'level': 'expert',
        'description': 'Protect quality and trade scope conditionally when pushed for a tighter date.',
        'ai_role': 'Client Director',
        'user_role': 'Delivery Lead',
        'starter_message': 'Our executive sponsor wants the full scope delivered two weeks earlier than planned. Can you make that happen?',
        'goals': [
            'Acknowledge the sponsor’s urgency',
            'Frame a conditional trade-off (scope/cost)',
            'Propose a concrete milestone plan',
        ],
        'goal_keywords': [
            ['understand', 'appreciate', 'urgency', 'priority', 'fair'],
            ['provided', 'if we', 'trade-off', 'scope', 'phase', 'instead', 'condition'],
            ['milestone', 'deliver', 'week', 'review', 'confirm', 'schedule'],
        ],
        'useful_phrases': [
            'I understand the urgency around the launch date.',
            'Provided we narrow phase-one scope, we can hit that date.',
            'What flexibility do you have on secondary features?',
        ],
        'follow_ups': [
            'I hear you on quality, though the launch event cannot slip. What options do we have?',
            'If we defer secondary reports to phase two, how quickly could you ship the core workflow?',
            'That sounds workable. What dependencies do you need from our team to hold that date?',
            'Agreed in principle. Please send a brief recap of the phased milestones by end of day.',
        ],
    },
    {
        'slug': 'resolving-escalation',
        'title': 'Resolving a Client Escalation',
        'level': 'expert',
        'description': 'De-escalate frustration with empathy, ownership, and predictable updates.',
        'ai_role': 'Frustrated Enterprise Client',
        'user_role': 'Account Director',
        'starter_message': 'This is the second outage affecting our checkout flow this month. How are you going to stop this from happening again?',
        'goals': [
            'Validate their frustration without defensiveness',
            'Take clear ownership of the fix',
            'Commit to a preventive action and update cadence',
        ],
        'goal_keywords': [
            ['understand', 'difficult spot', 'sorry', 'apologize', 'right to expect'],
            ['own', 'responsibility', 'personally', 'recovery', 'fix', 'root cause'],
            ['daily', 'update', 'milestone', 'automated', 'prevent', 'going forward'],
        ],
        'useful_phrases': [
            'I understand why this puts you in a difficult spot.',
            'You are right to expect stronger predictability from us.',
            'Going forward, I will personally confirm each milestone daily.',
        ],
        'follow_ups': [
            'Apologies are fine, but my leadership wants concrete proof this will not repeat.',
            'How will you communicate progress while the preventive fix is underway?',
            'Fair enough—when will we receive the full root-cause summary?',
            'Thank you for taking clear ownership. I appreciate the daily update commitment.',
        ],
    },
]


def get_scenario_by_identifier(identifier):
    needle = str(identifier or '').strip().lower()
    if not needle:
        return None
    for scenario in VOICE_SCENARIOS:
        if scenario['slug'].lower() == needle or scenario['title'].lower() == needle:
            return scenario
    return None
