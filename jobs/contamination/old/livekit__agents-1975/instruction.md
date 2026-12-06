AttributeError: type object 'RealtimeModel' has no attribute 'with_azure'

Hello team,
We are evaluating Livekit for using it for Voice AI agents using Azure Open AI realtime. However we are seeing below error.

Error Details: 
AttributeError: type object 'RealtimeModel' has no attribute 'with_azure'

Code -

from livekit.plugins import (
    cartesia,
    openai)
llm = openai.realtime.RealtimeModel.with_azure


here is my requirement file - 

livekit-agents>=1.0.11
livekit-plugins-openai>=1.0.11
livekit-plugins-cartesia>=1.0.11
livekit-plugins-azure>=1.0.11
livekit-plugins-elevenlabs
python-dotenv~=1.0
numpy