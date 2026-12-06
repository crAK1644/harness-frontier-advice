Elevenlabs issue livekit v1

<!--
Hello! Thanks for taking the time to file a bug report.

Before creating this issue, we kindly ask that you use the search functionality
to see if anyone else has already reported this issue.
Please include details such as environment, package versions, minimal examples,
and error logs, if applicable.
-->

Bug description: run the agent in a dockerized environment when the TTS service starts speaking it pronounces the words letter by letter especially in any language other than English. 

Docker version:  28.0.4
Python version: python:3.12-slim
Livekit version: latest

Elevenlabs configuration:  
             model="eleven_multilingual_v2",
             voice_id="nPczCjzI2devNBz1zQrb",
             voice_settings=elevenlabs.VoiceSettings(
             stability=0.5,
             similarity_boost=0.64,
             style=0.0,
              speed=1.0,
              use_speaker_boost=False,
             ),