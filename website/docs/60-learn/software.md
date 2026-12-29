# Computers and ROS 2

**Level: Understand.** Read [Frames and kinematics](kinematics.md) first.

**In one sentence:** a robot is several programs on several computers, and they talk by sending named messages over the network.

![Your computer, the GPU machine and the computer inside the robot](img/learn-a-computers.svg)

## The everyday picture

A restaurant has a waiter, a cook and a cashier. They work at the same time and pass notes.
If the cook changes, the waiter does not care, as long as the notes look the same.

A robot works like this. One program reads cameras, one decides, one drives motors.
They must run at the same time, at different speeds, sometimes on different machines.

| Computer | Its job | Why there |
|---|---|---|
| **robot computer** (inside the robot) | runs the motor controllers and camera drivers | close to the hardware, must never stall |
| **your PC** | dashboard, skills, safety checks | easy to change and debug |
| **GPU machine** (may be your PC) | runs the neural network | networks need a graphics card |

Which machine, which operating system and which port: see
[Computers and network](../20-hardware/computers.md). Here we learn the ideas.

## ROS 2 in five words

**ROS 2** (Robot Operating System 2) is not an operating system. It is a library for programs to send messages to each other.

| Word | Meaning | Restaurant |
|---|---|---|
| **node** | one running program in ROS | a worker |
| **topic** | a named stream; anyone may send, anyone may listen | the order board |
| **message** | one item on a topic, with a fixed type | one note |
| **service** | ask once, get one answer | "is table 4 free?" |
| **action** | a long task: goal, progress, result, can be cancelled | "cook this dish" |

A topic has no receiver list. The sender does not know who listens, or whether anyone does.

| Style | Reply? | Can cancel? | Use it for |
|---|---|---|---|
| topic | no | no | sensor data, streams of small commands |
| service | one | no | quick questions |
| action | progress and result | yes | a move that takes seconds |

### Messages this project uses

| Message type | Holds | Direction |
|---|---|---|
| `sensor_msgs/JointState` | joint names and positions | robot to you |
| `sensor_msgs/CompressedImage` | one JPEG or PNG frame | robot to you |
| `trajectory_msgs/JointTrajectory` | joint names and a list of timed points | you to robot |
| `control_msgs/FollowJointTrajectory` | an **action** around a trajectory | you to robot |
| `geometry_msgs/Twist` | a speed for the mobile base | you to robot |

## The layer underneath: delivery

Three settings decide whether two programs hear each other at all. All three fail **silently**.

| Setting | What it is | If it differs |
|---|---|---|
| **ROS domain** | a number that separates robot systems | you see no topics |
| **RMW** | the transport library; this robot uses **Zenoh** | you see no topics |
| **QoS** | delivery rules of one topic, such as *reliable* or *best effort* | you see the topic, but get no data |

**Reliable** resends a lost message. **Best effort** does not: good for camera frames, where a new one comes anyway.
A reliable listener cannot connect to a best-effort sender.

A simulator here uses another domain and another RMW than the real robot, on purpose.
A test can then never move real motors. The values are in [Computers and network](../20-hardware/computers.md).

## Two roads from your code to a motor

This is the most useful picture on the page. This repository has two ways to move an arm.

![A skill goes through the motion service; a policy publishes straight to the controller topics](img/learn-a-paths.svg)

| | Road 1: skills and buttons | Road 2: the learned policy (`vla_bin`) |
|---|---|---|
| Carried by | HTTP, then a ROS 2 **action** | a ROS 2 **topic** |
| How often | once per move | many times a second |
| Waits for the result | yes | no |
| Safety checks | arm/disarm, joint limits, speed and step caps | its own: armed check, joint limits, speed and jump limits |
| Code | `real/service.py`, `real/ros2_link.py` | `skills/_vla_io.py` |

Road 2 does **not** pass the motion service's speed cap. The code says so itself:

```python linenums="256" title="aiworker_robot/skills/_vla_io.py, lines 256-262 (what the direct road checks)"
--8<-- "aiworker_robot/skills/_vla_io.py:256:262"
```

See [Safety](safety.md) for what stops each road.

## Road 1: a skill, the service, an action

A **skill** is one robot ability with a name, such as `movej` ("move the arm joints").

```python linenums="52" title="aiworker_robot/skills/arm.py, lines 52-64 (movej)"
--8<-- "aiworker_robot/skills/arm.py:52:64"
```

The skill does not talk to ROS. It asks a **motion service** over HTTP (the protocol of web pages).

| Step | Who | What happens |
|---|---|---|
| 1 | dashboard | sends `movej` to the robot API |
| 2 | skill | checks the arguments, converts degrees to radians |
| 3 | motion service | checks armed, stopped, limits; cuts each command to one small step, so the skill asks again until there |
| 4 | ROS 2 link | sends an action goal to the controller |
| 5 | controller (robot computer) | drives the motors, reports the result |

The link to ROS is small. It listens to one topic and opens one action client per controller:

```python linenums="145" title="aiworker_robot/real/ros2_link.py, lines 145-152 (listen and act)"
--8<-- "aiworker_robot/real/ros2_link.py:145:152"
```

A **controller** is the program that takes a target and moves motors. This robot has one for each arm,
one for the head and one for the lift. A trajectory sent to it looks like this in code:

```python linenums="270" title="aiworker_robot/real/ros2_link.py, lines 270-281 (build a trajectory)"
--8<-- "aiworker_robot/real/ros2_link.py:270:281"
```

`time_from_start` says by when the joints should be there. [Trajectories](trajectories.md) is all about that field.

??? note "Details: one process or two"
    The service can run as its own server or inside the API process. Same checks, one network hop less.

    ```python linenums="56" title="aiworker_robot/serve.py, lines 56-68 (start the motion service inside)"
    --8<-- "aiworker_robot/serve.py:56:68"
    ```

## Road 2: a policy publishes on topics

A learned policy needs a new target many times a second. Starting an action and waiting for its result is too slow.
So the code publishes a trajectory with **one point** on the topic the controller already listens to.

```python linenums="164" title="aiworker_robot/skills/_vla_io.py, lines 164-171 (publisher and one command)"
--8<-- "aiworker_robot/skills/_vla_io.py:164:171"
```

Reading the cameras is the mirror image: subscribe, and keep only the newest frame.

```python linenums="113" title="aiworker_robot/skills/_vla_io.py, lines 113-126 (newest frame, never a stale one)"
--8<-- "aiworker_robot/skills/_vla_io.py:113:126"
```

The age check matters. A frozen camera still has a last frame. Without the check, the policy would act on the past.

## The policy server

The neural network runs in its own program, often on another machine. Here it is the sibling project `vlaserve`.

![The skill sends images, state and text to the policy server and gets a chunk of actions back](img/learn-a-serving.svg)

| Question | Answer |
|---|---|
| Protocol | HTTP, with a compact binary body (MessagePack) |
| Sent | camera images, the state vector, the task sentence |
| Received | a **chunk**: several future actions at once |
| Why separate | the model can change without touching robot code |

The client code belongs to `vlaserve` (`vlaserve/client.py`) and is not copied here.
Chunks are explained in [Imitation learning](imitation.md).

## Time is part of the message

Each road has a delay between "the world looked like this" and "the motor moved".

| Delay | Where |
|---|---|
| camera exposure and compression | robot computer |
| network | both directions |
| model thinking time | GPU machine |
| controller and motor | robot |

None of these is zero. Much of [Control loops](control-loop.md) is about living with them.

!!! note "Clocks"
    Two computers do not agree on the time. To judge how old a reading is, this code uses the time
    the message **arrived** on your machine, not the time stamped by the robot.

    ```python linenums="188" title="aiworker_robot/real/ros2_link.py, lines 188-192 (keep the arrival time)"
    --8<-- "aiworker_robot/real/ros2_link.py:188:192"
    ```

## Containers

The software runs in **containers** (Docker): boxed Linux environments with their own libraries.
The robot computer and your PC can run different operating system versions and still share the same ROS 2 release.

| You gain | You must remember |
|---|---|
| the same libraries on every machine | a file inside a container may vanish with it |
| no changes to your host system | network settings must be passed into the container |

Which containers exist: [Containers](../40-simulation/containers.md).

## Common mistakes

| Mistake | What you see | Fix |
|---|---|---|
| wrong domain id or RMW | no topics at all | check the environment of **your** shell |
| a typo in a topic name | silence, no error | list topics, copy the name |
| QoS mismatch | topic listed, no data | `ros2 topic info <topic> -v` |
| using the newest frame without its age | the robot acts on an old picture | refuse frames older than a limit |
| two programs commanding one arm | jerky motion, they fight | one commander at a time |
| assuming a topic command was received | nothing moves, nothing complains | read the joint state back |

## Try it

A toy topic system in pure Python. It shows the two silent failures: a wrong name, and old data.
Save as `try_topics.py` and run `python3 try_topics.py`.

```python
class Bus:
    """A toy of ROS 2 topics: publisher and subscriber only share a name."""

    def __init__(self):
        self.subscribers = {}

    def subscribe(self, topic, callback):
        self.subscribers.setdefault(topic, []).append(callback)

    def publish(self, topic, message):
        for callback in self.subscribers.get(topic, []):
            callback(message)
        return len(self.subscribers.get(topic, []))  # how many heard it


bus, latest = Bus(), {}
bus.subscribe('/joint_states', lambda message: latest.update(state=message))
print(bus.publish('/joint_states', {'t': 10.0, 'elbow': -1.57}))  # right name
print(bus.publish('/joint_state', {'t': 10.1, 'elbow': -1.00}))  # one letter missing
age = 11.5 - latest['state']['t']  # it is now 11.5 s and nothing new arrived
print(latest['state']['elbow'], f'age {age:.1f} s', 'STALE' if age > 1.0 else 'fresh')
```

Output (run for this page):

```text
1
0
-1.57 age 1.5 s STALE
```

Change the code so that `publish` raises an error when nobody listens. Then ask: why does real ROS 2 not do that?

## Sources and status

Read: `aiworker_robot/skills/arm.py`, `skills/_vla_io.py`, `real/ros2_link.py`, `serve.py`, `docs/real_robot.md`,
and the request code of `vlaserve`'s client. The script was run. No ROS 2 program was started.

**Next:** [Control loops and rates](control-loop.md)
