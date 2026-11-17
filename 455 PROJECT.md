455 Project  
Darron Li  
Jackson Lusk  
Kellam Adams

**1\. Evaluating Zero-Trust Network Segmentation and Least-Privilege Access Controls**

## **2\. Short Description**

We will design and implement a small segmented network that follows Zero Trust principles by separating users, servers, administrative systems, and logging services into different network zones. We will compare the segmented network against a flat network to evaluate how effectively least-privilege firewall rules, encrypted communication, authentication, and centralized logging reduce unauthorized access and lateral movement while maintaining acceptable network performance. We will also simulate a compromised user machine to compare which systems it can reach in the flat and segmented networks. Additionally, we will test permitted and blocked connections while using packet captures and centralized logs to verify whether unauthorized access attempts can be detected.

## **3\. Team Members and Responsibilities**

**Jackson Lusk**

* Lead network topology and segmentation setup.  
* Configure network zones and assist with firewall and routing rules.  
* Help conduct connectivity and performance testing.

**Kellam Adams**

* Lead service configuration, including web services, SSH authentication, and encrypted communication.  
* Configure centralized logging.  
* Help test authentication and failure scenarios.

**Darron Li**

* Lead experimental design, testing, and data collection.  
* Develop and test least-privilege access policies with the team.  
* Measure latency, throughput, allowed/blocked connections, and performance overhead.  
* Organize experiment results and analysis.

All team members will contribute to testing, documentation, the final report, and presentation, and all members will understand the complete system architecture as required by the project guidelines. Final Project Guidelines

## **4\. Objective**

The main technical question of this project is:

*How effectively can Zero-Trust network segmentation and least-privilege access controls reduce unauthorized access and lateral movement while maintaining acceptable network performance?*

We also want to determine how much performance overhead is introduced by segmentation, firewall filtering, encryption, and authentication compared with a flat network.

## **5\. Motivation**

Traditional flat networks often allow devices on the same internal network to communicate with each other even when that communication is unnecessary. If one device becomes compromised, this can make it easier for an attacker to move laterally to other systems.

Zero Trust instead assumes that being connected to the internal network does not automatically make a device or user trusted. Access should only be allowed when it is specifically required.

This project will investigate whether a small Zero-Trust-style network can limit unnecessary communication without significantly reducing network performance. It will also allow us to examine the tradeoff between stronger access controls and the additional complexity and overhead they introduce.

## **6\. Block Diagram or Network Architecture**

For the proposal diagram, we will create a network with approximately four logical zones:

* ***User Zone***  
  * Regular client  
  * Administrative client  
* ***Server Zone***  
  * Web server  
  * SSH-accessible server  
* ***Management Zone***  
  * Centralized logging server  
* ***Firewall/Router***  
  * Controls communication between all zones

Example traffic policies will include:

* Regular client → HTTPS server: **Allowed**  
* Regular client → SSH server: **Denied**  
* Administrative client → SSH server: **Allowed**  
* Server → unrelated client systems: **Denied**  
* Systems → centralized logging server: **Allowed where required**  
* Unspecified inter-zone traffic: **Denied by default**

The diagram will also show HTTPS, SSH, logging traffic, firewall enforcement points, and locations where packet captures and performance measurements will be collected.

Your professor explicitly requires the architecture diagram to show hosts, services, links, protocols, data flows, and measurement points. Final Project Guidelines

Because the assignment says generative AI should not be used to generate project diagrams, you should draw this diagram yourselves in something like Google Drawings, PowerPoint, or diagrams.net rather than submitting an AI-generated one. Final Project Guidelines

## **7\. Methodology**

The project will be completed in several stages.

First, we will create a baseline flat network where the client and server systems can communicate with minimal restrictions. We will test connectivity between systems and measure baseline latency and throughput.

Next, we will divide the network into separate user, server, and management zones. A firewall or routing system will control communication between these zones.

We will then configure a default-deny policy, where communication between zones is blocked unless a specific rule permits it. Different access permissions will be assigned to regular and administrative clients.

Encrypted services will then be introduced using HTTPS for web traffic and SSH for administrative access. SSH key authentication will be used for administrative access.

Centralized logging will be configured so that important connection attempts and firewall events can be collected in one location.

After implementation, we will repeat the same connectivity and performance tests used in the flat network. Tests will include:

* Authorized HTTPS access  
* Unauthorized SSH access  
* Authorized administrator SSH access  
* Client-to-client communication  
* Attempts to reach management systems  
* Server-to-client communication  
* Lateral movement attempts from a simulated compromised client  
* Failure caused by an incorrect firewall rule  
* Authentication failure using an invalid SSH key  
* Centralized logging server failure

We will compare the flat and segmented networks under the same test conditions.

The assignment specifically expects a baseline, test conditions, comparisons, and a clear experimental plan. Final Project Guidelines

## **8\. Tentative Tools and Techniques**

Potential tools include:

* Docker containers or Linux network namespaces  
* Linux virtual networking  
* `iptables` or `nftables`  
* Nginx  
* HTTPS/TLS  
* OpenSSH  
* SSH public-key authentication  
* `rsyslog` or similar centralized logging software  
* `iperf3`  
* `ping`  
* `curl`  
* Wireshark  
* `tcpdump`  
* Bash or Python scripts for repeatable testing and data collection

The exact tools may change depending on compatibility and implementation difficulty.

## **9\. Success Criteria**

The project will be considered successful if:

* Separate network zones can be created and communicate through controlled paths.  
* Authorized traffic is successfully allowed.  
* Unauthorized traffic is successfully blocked.  
* A regular client cannot access administrator-only services.  
* Lateral communication between unrelated systems is restricted.  
* HTTPS and SSH provide encrypted communication.  
* Administrative SSH access requires valid authentication.  
* Firewall and access events can be recorded through centralized logging.  
* Experimental results can be reproduced consistently.  
* Network performance can be measured before and after segmentation.  
* Performance overhead remains measurable and small enough that permitted services remain usable.

A useful result would also include identifying cases where the controls do not behave as expected and explaining why.

## **10\. Failure Criteria and Risks**

Possible challenges include:

**Firewall configuration errors:**  
Incorrect rules may accidentally block required services or allow unintended access. We will test rules individually and maintain a known working baseline configuration.

**Container or virtual-network configuration problems:**  
Routing between separate network segments may be more difficult than expected. If necessary, we can reduce the number of network zones while preserving the main segmentation experiment.

**Centralized logging configuration issues:**  
If remote logging is difficult to configure, we can first collect firewall and service logs locally and then extend the system to centralized logging.

**Certificate configuration issues:**  
Self-signed certificates may generate warnings or require manual certificate trust configuration.

**Performance measurements may show little difference:**  
Zero-Trust controls may produce very small performance overhead on a small local network. This would still be a valid result, as long as measurements are repeatable and the limitation of the test environment is discussed.

**Time limitations:**  
Additional features will only be added after the core segmentation, firewall, encryption, authentication, and logging system is working.

The project guidelines specifically expect risks, dependencies, limitations, and backup plans to be identified in the proposal. Final Project Guidelines

## **11\. Evaluation Metrics**

We will evaluate both security behavior and network performance.

**Access-control metrics**

* Number or percentage of authorized connection attempts that succeed  
* Number or percentage of unauthorized connection attempts that are blocked  
* Ability to prevent client-to-client lateral movement  
* Ability to prevent access to administrator-only services  
* Whether denied events are correctly recorded in logs

**Performance metrics**

* Round-trip latency  
* TCP throughput  
* Connection establishment time  
* HTTPS request response time  
* Performance difference between the flat and segmented networks

**Reliability metrics**

* Behavior when the logging server becomes unavailable  
* Recovery after correcting a firewall misconfiguration  
* Authentication behavior with valid and invalid credentials

Throughput, latency, resource overhead, recovery behavior, and similar measurements are specifically listed as appropriate evaluation measures in the assignment. Final Project Guidelines

## **12\. Timeline**

**October 8 — Proposal**

* Finalize project scope  
* Receive project approval  
* Complete initial network architecture

**October 9–23**

* Build baseline flat network  
* Configure hosts and basic services  
* Establish baseline connectivity tests

**October 24–November 6**

* Implement network segmentation  
* Configure firewall policies  
* Implement HTTPS and SSH authentication

**November 7–19**

* Configure centralized logging  
* Begin permitted/denied traffic testing  
* Begin performance measurements  
* Prepare preliminary results

**November 20 — Midterm Check-In**

* Submit working architecture  
* Show implementation evidence  
* Provide preliminary experiment results

**November 21–December 4**

* Complete lateral-movement and failure testing  
* Repeat experiments  
* Gather final measurements

**December 5–11**

* Analyze data  
* Create graphs and tables  
* Refine network configuration where appropriate

**December 12–18**

* Complete final report  
* Prepare presentation  
* Organize code, configuration files, logs, and README  
* Prepare demonstration

The official project milestones are proposal on October 8, check-in on November 20, and final materials on December 18\. Final Project Guidelines

## **13\. Expected Deliverables**

The final project will include:

* **Network architecture diagram**  
* **Firewall and routing configurations**  
* **Container or network configuration files**  
* **Service configurations**  
* **HTTPS/TLS configuration**  
* **SSH authentication configuration**  
* **Centralized logging configuration**  
* **Repeatable test procedures or scripts**  
* **Sanitized packet captures where useful**  
* **Connectivity test results**  
* **Performance measurements**  
* **Experiment logs**  
* **Tables and graphs comparing the flat and segmented networks**  
* **README with setup and execution instructions**  
* Final project report  
* Final presentation slides  
* Technical demonstration or recorded backup demonstration

These deliverables align with the assignment requirement to provide code/configuration, documentation, experiment evidence, diagrams, logs, a report, slides, and supporting material.

