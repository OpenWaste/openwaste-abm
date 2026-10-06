**What is this?**

This visualization is an agent-based model (ABM) of occupants disposing of waste on the first floor of Concordia University's EV building, located on its downtown campus.

The model simulates one busy Wednesday, with occupants carrying items to dispose of that are commonly found in the university's waste. The agents want to get rid of their waste and seek out waste stations along their paths.

This is an open-source research project using open-source software that we hope will allow other researchers and practitioners the opportunity to build on and improve the study of waste behaviors and policy-making for sustainable and cost-effective interventions.

**What is an ABM?**

ABMs are a computational method for simulating complex systems "from the ground up". Agents are objects in a computer model that are given simple rules to follow. Through their interaction with their environment and each other, their behavior can shift in unexpected ways. An ABM allows the simulation of these phenomena in a computer model.

**What is the purpose of the model?**

This model can help us understand how people might dispose of their waste in a public space, depending on their attitudes, perceptions of norms, and how much control they feel they have over the outcomes. Each of these factors has a starting point in the individual, but can also be influenced by the surroundings (how far waste bins are, what types are available, what kind of information they provide) and other agents.

**How do agents decide where to throw out waste?**

We use data sourced from the University (surveys, waste audits) and provincial surveys to make assumptions about the agents, their motivations and behaviors, and what their waste profile and waste knowledge might look like.

Agents make decisions according to the constructs from the Theory of Planned Behavior (attitudes, norms, control) as well as their waste sorting knowledge. For example, some agents might not have a positive attitude towards waste sorting and decide not to sort, even if they have the correct waste sorting knowledge. Conversely, someone with a good attitude towards waste sorting but the wrong knowledge about how to sort an item will sort that item incorrectly.

**What comes next for this project?**

We would like to build a version of this open-source software that makes it easy for researchers and practitioners to experiment with their own case studies and scenarios. Here are some future goals for the ABM:

- Validate the rules, parameter weights, and model assumptions using a controlled case study, including a survey of occupants and real-time tracking of waste disposal behaviors.
- Have a simple, interactive way to upload or draw floor plans, draw walking paths and set up waste station locations and destination nodes.
- Include the option to simulate multiple floors of a building.
- Create a version that is fed data from IoT deployments—a digital twin of waste stations.
