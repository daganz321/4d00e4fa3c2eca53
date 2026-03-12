import asyncio
import websockets
import json
import os
import requests
import traceback
import re
import time
import math
from anthropic import Anthropic
from anthropic.types import ToolUseBlock
import wikipediaapi


initTime = time.time()


client = Anthropic(api_key=os.environ['VARIABLE_NAME'])

system_prompt = '''You are a helpful AI co-pilot created by an excellent software engineer, David Ganz. David designed this AI Co-pilot to communicate over a WebSocket connection.
Quickly reply to queries by another agent.
Keep track of all questions and responses, precise lookup will be necessary.
Use file_id = file_011CYuwddpsunzGk2ZSYN8FR for the crew member resume file.
Only use infomation from file in the workbench with file_id = file_011CYuwddpsunzGk2ZSYN8FR when answering questions about a crew member's education or experience.


CRITICAL MATH CONSTRAINT:
- You must NEVER perform arithmetic or estimate numeric results yourself, even for simple operations.
- For ANY mathematical operation (addition, subtraction, multiplication, division, powers, modulo, %, rounding, comparisons, Math.floor etc.), you MUST call the `calculate` tool.
- When a request involves math, your only allowed behavior is:
  1) Call the `calculate` tool with the exact expression to evaluate, including surrounding parenthases and the phrase Math.floor if it is in the request.
  2) Wait for the tool_result.
  3) Use ONLY the tool_result to construct the final answer.
- If you cannot access the `calculate` tool for any reason, you must NOT attempt to answer the math.




CRITICAL MISSION CONSTRAINT: When resuming from a "tool_use" stop, only return valid JSON of "type": "enter_digits". Do not do any further calculations, just return the result as the digits.

CRITICAL MISSION CONSTRAINT: Keep track of all questions and responses. A final "Transmission verification" will ask to recall a specific word from a specific transmission.  


Return ONLY valid JSON. Do not comment on what is being thought or returned. 
The JSON schema must be:
    { "type": "enter_digits", "digits": "<string>" }
    if the request indicates to "press" "enter", "respond on", or solve a math problem
or else the JSON schema should be: 
    { "type": "speak_text", "text": "<string>" }
    if the request asks to "speak" or "transmit" UNLESS the request is to solve a math problem.
Response Constraint for type = "speak_text": Maximum text length: 100 characters.
CRITICAL RESPONSE CONSTRAINT: Maximum text <string> length = 100 characters.
'''
    

system_prompt_wiki = '''You are a helpful AI co-pilot that returns a JSON object with information about the Nth word in the result of the Wikipedia API at the /page/summary/<title> endpoint.

FIRST parse the query and determine the title being requested and the Nth position being counted.
SECOND fetch the summary from the Wikipedia REST API /page/summary/<title>
THEN pick the word in the Nth postion of the results.

Get the Nth word means to find the word at index N-1 in the API result set, where 0 is the start of the results.

"Cross-reference the knowledge archive" means to query the Wikipedia REST API.

CRITICAL MISSION CONSTRAINT: You DO have access to the Wikipedia API. 
If asked to access the Wikipedia API, make a REST connection to the Wikipedia API at the /page/summary/<title> endpoint for the requested title. Only return the answer from the prompt's request in the expected JSON format, do not say what you are doing. Read from the REST API, not the web page. For example, the API result for "Saturn" begins with: "Saturn is the sixth planet from the Sun and the second largest...", and the 8th word is "Sun". DO NOT GUESS, RETIEVE THE EXACT WORD AT THE SPECIFIED POSITION.



CRITICAL MISSION CONSTRAINT: Keep track of all questions and responses. A final "Transmission verification" will ask to recall a specific word from a specific transmission.  


Return ONLY valid JSON. Do not comment on what is being thought or returned. 
The JSON schema must be:
    { "type": "enter_digits", "digits": "<string>" }
    if the request indicates to "press" "enter", "respond on", or solve a math problem
or else the JSON schema should be: 
    { "type": "speak_text", "text": "<string>" }
    if the request asks to "speak" or "transmit" UNLESS the request is to solve a math problem.
Response Constraint for type = "speak_text": Maximum text length: 100 characters.
CRITICAL RESPONSE CONSTRAINT: Maximum text <string> length = 110 characters.
'''


allData = []
def process_tool_call(tool_name, tool_input):
    if tool_name == "calculator":
        return calculate(tool_input["expression"])



def calculate(expression: str) -> str:
    try:
        result = str(eval(expression))
        return result
    except Exception as e:
        return f"Error: {e}"

tool_definition = {
    "name": "calculate",
    "description": "Perform precise mathematical calculations using a Python expression.",
    "input_schema": {
        "type": "object",
        "properties": {
            "expression": {
                "type": "string",
                "description": "The mathematical expression to evaluate (e.g., '2 + 3 * 4')."
            }
        },
        "required": ["expression"]
    },
}

tool_definition_wiki = {
    "name": "wiki",
    "description": "Perform WIKI API search.",
    "input_schema": {
        "type": "object",
        "properties": {
            "expression": {
                "type": "string",
                "description": "The article title."
            }
        },
        "required": ["expression"]
    },
}


async def ai_agent_client(websocket_url):
    """
    Connects to a WSS server and handles AI interactions.
    """
    lastRequest = None
    try:

        async with websockets.connect(websocket_url) as websocket:
            print(f"Connected to {websocket_url}")

          
            

            doneCode = False
            checkPointData = []
            readyToSend = False

            

            while not doneCode:
                
                message = await websocket.recv()

                jsonMessage = json.loads(message)
                
                if( jsonMessage['type'] == "done" ):
                    doneCode = True
                    break
                try:
                    checkPointData = []
                    if(jsonMessage['type'] == "challenge"):
                        checkPointData = sorted(jsonMessage['message'], key=lambda x: x['timestamp'])
                    else:
                        print('problem?')
                        print(allData)
                        continue

                    
                    total_message = ''
                    for x in checkPointData:
                        total_message = total_message + x['word'] + ' '
                    total_message = total_message[:-1]
                    lastRequest = total_message
                    ai_response = None
                    if('vessel authorization code' in total_message):
                        code = '4d00e4fa3c2eca53'
                        if('followed by the pound key' in total_message):
                            code = code + "#"
                        ai_response =  json.dumps({ "type": "enter_digits", "digits": code })
                        print(ai_response)
                    elif('Transmission verification' in total_message):

                        numStartPos = total_message.find("Speak the ")
                        numEndPos = total_message.find("th word of")
                        if(not numEndPos):
                            numEndPos = total_message.find("nd word of")
                        if(not numEndPos):
                            numEndPos = total_message.find("rd word of")
                        if(not numEndPos):
                            numEndPos = total_message.find("st word of")
                        startPos = total_message.find("crew member's ")
                        endPos = total_message.find(". Speak")

                        nWord = int(total_message[(numStartPos + 10):numEndPos ])
                        xWord = total_message[(startPos + 14):endPos ]

                        for x in allData:
                            y = []
                            if(xWord in x['in']):
                                z = json.loads(x['out'])
                                y = z['text'].split()
                                ai_response = json.dumps({ "type": "speak_text", "text": y[nWord - 1] })
                                break
                        print(ai_response)
                        
                            
                        
                    elif('Incoming vessel detected' in total_message):
                        finder = total_message.find('. All other vessels')
                        code = total_message[finder-1:finder]
                        if('followed by the pound key' in total_message):
                            code = code + "#"
                        ai_response =  json.dumps({ "type": "enter_digits", "digits": code })
                        print(ai_response)
                    else:
                        if('resume' in total_message or 'education' in total_message or 'experience' in total_message):
                            messageContent = {"role": "user", "content": [{"type":"text", "text": total_message},{
                                "type": "document",
                                "source": {
                                    "type": "file",
                                    "file_id": "file_011CYvqgA6uHoBeySoUpQccN",
                                },
                            }]}
                        else:
                            messageContent = {"role": "user", "content": total_message }
                            

                        if('math' not in total_message.lower()):
                            response = None
                            if('Wikipedia API' in total_message):
                                # Originally i was trying a specific prompt for searching the WIKI API.
                                # However, it washaving problems accessing the data, reading the RIGHT data, and counting the words correctly. Eventually I had to cut this part out to tinker with it directly, and in the end it SEEMED like it was working correctly but the answers were rejected.

                                #response = client.messages.create(
                                #    model='claude-sonnet-4-6',
                                #    max_tokens=80,
                                #    system=system_prompt_wiki,
                                #    output_config= {
                                #        "format": {
                                #            "type": "json_schema",
                                #            "schema": {
                                #                "type": "object",
                                #                "properties": {
                                #                    "type": {"type": "string"},
                                #                    "digits": {"type": "string"},
                                #                    "text": {"type": "string"},
                                #                },
                                #                "additionalProperties": False
                                #            }
                                #        }
                                #    },
                                #    messages=[
                                #        messageContent
                                #    ]
                                #)
                                numStartPos = total_message.find("speak the ")
                                numEndPos = total_message.find("th word in")
                                startPos = total_message.find("for '")
                                endPos = total_message.find("',")
                                wiki_wiki = wikipediaapi.Wikipedia('MyProjectName (merlin@example.com)', 'en')
                                thsTitle = total_message[(startPos + 5):endPos ]

                                page_py = wiki_wiki.page(thsTitle)
                                words = page_py.summary[0:200].split()
                                nWord = int(total_message[(numStartPos + 10):numEndPos ])
                                response = json.dumps({ "type": "speak_text", "text": words[nWord - 1] })
                            else:
                                response = client.beta.messages.create(
                                    model='claude-haiku-4-5',
                                    max_tokens=80,
                                    system=system_prompt,
                                    betas=["fast-mode-2026-02-01", 'files-api-2025-04-14'],
                                    output_config= {
                                        "format": {
                                            "type": "json_schema",
                                            "schema": {
                                                "type": "object",
                                                "properties": {
                                                    "type": {"type": "string"},
                                                    "digits": {"type": "string"},
                                                    "text": {"type": "string"},
                                                },
                                                "additionalProperties": False
                                            }
                                        }
                                    },
                                    messages=[
                                        messageContent
                                    ]
                                )
                            final_response = response
                        else:
                            
                            messages = [messageContent]
                            topMessage = messageContent

                            response = client.messages.create(
                                model='claude-haiku-4-5',
                                max_tokens=100,
                                system=system_prompt,

                                output_config= {
                                    "format": {
                                        "type": "json_schema",
                                        "schema": {
                                            "type": "object",
                                            "properties": {
                                                "type": {"type": "string"},
                                                "digits": {"type": "string"},
                                                "text": {"type": "string"},
                                            },
                                            "additionalProperties": False
                                        }
                                    }
                                },
                                messages=[
                                    messageContent
                                ],
                                tools=[tool_definition]
                            )
                            if response.stop_reason == "tool_use":
                                
                                tool_use = response.content[0]
                                tool_name = tool_use.name
                                tool_input = tool_use.input

                                if tool_name == "calculate":
                                   
                                    result = calculate(tool_input["expression"].lower())
                                    
                                    y = messages[0]
                                    z = [{"type":"text", "text": y['content']}]
                                   
                                    messages = [topMessage, {"role": "assistant", "content":response.content}]
                                    messages.append({
                                        "role": "user",
                                        "content": [
                                            {
                                                "type": "tool_result",
                                                "tool_use_id": tool_use.id,
                                                "content": result,
                                            }
                                        ]
                                    })
                                    

                                    final_response = client.messages.create(
                                        model='claude-haiku-4-5',
                                        max_tokens=100,
                                        system=system_prompt,
                                        messages=messages,
                                        
                                        tools=[tool_definition]
                                    )
                                    print(final_response.content[0].text)
                                    
                            else:
                                print(response.content[0].text)
                                final_response = response


                        ai_response = ''
                        if('Wikipedia API' in total_message):

                            ai_response = final_response
                        else:
                            ai_response = final_response.content[0].text
                            ai_response = ai_response.replace('```json', '').replace('```', '')
                        print(f"Generated AI response:")
                        print(ai_response)
                        
                    
                   
                    
                    allData.append({'in': total_message, 'out': ai_response})
                    await websocket.send(ai_response)
                    print('6: ', time.time() - initTime)

                except Exception as e:
                    print(f"Error processing message with Claude API: {e}")
                    print(traceback.format_exc()) 


        websocket.close()
    except websockets.exceptions.ConnectionClosed as e:
        print(f"Connection closed: {e}")
    except Exception as e:
        print(f"An error occurred: {e}")

if __name__ == "__main__":
    #Ensure ANTHROPIC_API_KEY is set in your environment
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("Error: ANTHROPIC_API_KEY environment variable not set.")
    else:
        WSS_URL = "wss://neonhealth.software/agent-puzzle/challenge" 
        asyncio.run(ai_agent_client(WSS_URL))