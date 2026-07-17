# Intelligent PPE Compliance Monitoring System

## Abstract

This thesis presents the design, development, and evaluation of an intelligent workplace safety monitoring system for detecting non-compliance with personal protective equipment (PPE) requirements. The proposed system integrates computer vision, object detection, rule-based violation logic, and a web-based management interface to monitor workers in real time through camera feeds. By identifying missing helmets, vests, masks, and glasses, the system provides a scalable and automated approach to occupational safety supervision. The solution also supports evidence capture, user administration, and alert escalation, thereby contributing to safer and more accountable industrial environments.

---

## 1. Introduction

### Project Images and Visual Evidence

Screenshots and supporting images for the project can be stored in the [images_project](images_project) directory. These images may include dashboard screenshots, camera setup views, violation evidence, and workflow examples. Keeping them in a dedicated folder makes the project easier to present, review, and document.

### 1.1 Background

Occupational safety remains a critical concern in construction sites, manufacturing facilities, warehouses, and similar workplaces where workers are exposed to potentially hazardous conditions. The use of personal protective equipment is a fundamental control measure for preventing injuries and reducing workplace accidents. However, manual supervision of PPE compliance is often inconsistent, labour-intensive, and difficult to sustain over time.

In recent years, advancements in artificial intelligence and computer vision have enabled automated visual monitoring solutions that can supplement traditional safety practices. These systems can detect objects, classify worker attributes, and identify unsafe behaviour with increasing accuracy. The present project explores this technological capability in the context of PPE compliance monitoring.

### 1.2 Problem Statement

Traditional PPE compliance monitoring depends largely on human observation, which is vulnerable to fatigue, limited coverage, and delayed intervention. As a result, unsafe behaviour may go unnoticed until after an incident has occurred. There is therefore a need for an automated and reliable monitoring system that can continuously assess compliance and provide timely evidence for safety enforcement.

### 1.3 Aim of the Study

The aim of this project is to develop an intelligent system that can automatically detect PPE non-compliance in real time and support safety management through a web-based monitoring platform.

### 1.4 Objectives

The main objectives of this study are to:

1. Design and implement a real-time PPE detection system using computer vision.
2. Integrate the detection engine with a web-based dashboard for monitoring and review.
3. Support evidence storage through snapshots and video clips for compliance investigation.
4. Provide administrative tools for camera configuration, location setup, user assignment, and alert management.
5. Evaluate the practical usefulness of the system in improving workplace safety oversight.

### 1.5 Scope of the Study

The project focuses on the development of a prototype PPE monitoring solution capable of operating with live camera streams or recorded video sources. The system is intended for monitoring compliance in industrial and construction environments and for supporting supervisors and administrators with actionable safety information.

---

## 2. Literature Review and Theoretical Background

The field of intelligent surveillance has evolved significantly with the emergence of deep learning-based object detection models. Among these, YOLO (You Only Look Once) models have demonstrated strong performance in real-time detection tasks due to their balance between speed and accuracy. In safety-critical environments, such models can be adapted to detect protective gear and identify human non-compliance.

Existing approaches to intelligent monitoring often focus on either detection alone or basic alerting systems. However, comprehensive solutions require more than accurate recognition; they must also integrate data management, evidence logging, user roles, and escalation workflows. This project addresses that broader need by combining detection, administration, and alert communication within a unified platform.

The proposed solution is therefore positioned at the intersection of computer vision, intelligent monitoring, and workplace safety management.

---

## 3. Methodology

### 3.1 System Architecture

The system is implemented as a layered platform consisting of a detection engine, backend services, and a web dashboard. The detection engine handles video analysis and PPE classification, the backend services manage user accounts, alerts, and violation records, and the web dashboard provides monitoring and administration capabilities for supervisors and administrators.

The system is designed as a multi-layered application comprising:

- a detection layer responsible for video analysis and PPE classification,
- a service layer responsible for rules, persistence, and alerting,
- a web layer responsible for access to the single unified dashboard and administrative control.

This architecture allows the system to separate image processing from business logic and user interaction, making the solution modular and extendable.

### 3.2 Detection Approach

The detection pipeline uses a trained YOLO-based model to identify persons and relevant PPE items within a video frame. The system evaluates whether required items such as helmets, vests, masks, or glasses are present. Once a violation is detected, the application applies internal rule-based logic to confirm the event and reduce false alarms.

### 3.3 Evidence and Alert Management

To strengthen accountability and traceability, each detected violation is associated with supporting evidence. The system stores snapshots and short clips that can be reviewed later by supervisors. In addition, the application can notify assigned users through email-based escalation mechanisms, enabling faster response to serious or repeated violations.

The system also supports account creation workflows in which a newly created user can receive an email containing a temporary password. The user is expected to change this password at first login, which improves both usability and security.

### 3.4 Administrative Functionality

The system includes a dashboard for the system administrator to configure locations, define restricted zones, connect cameras, manage users, and assign alert recipients. This administrative layer is essential for tailoring the monitoring solution to the physical layout and operational requirements of a workplace.

Changes made through the camera setup interface, including updates to violation rules and policy definitions, are propagated to the running detection process while the system is active. The updated configuration is used for subsequent frames and future detections, although previously recorded violations remain unchanged.

---

## 4. System Design and Implementation

### 4.1 Technology Stack

The implementation uses a combination of modern software tools and libraries:

- Python as the primary backend language,
- FastAPI for web service and route management,
- YOLOv8 and PyTorch for object detection,
- OpenCV and NumPy for image and video processing,
- HTML, CSS, and JavaScript for the web interface,
- FFmpeg for video clip generation,
- SMTP-based email alerts for notification.

### 4.2 Core Components

The system is organized into several functional modules:

- detection pipeline for image analysis and violation identification,
- services for user management, camera policies, escalation, and violation logging,
- web routes for dashboard pages and API access,
- frontend pages for the single unified monitoring and administration dashboard,
- data and storage directories for configuration and evidence files,
- model loading and download support for the YOLO weights required by detection.

### 4.3 Workflow

The operational workflow of the system is as follows:

1. A camera source provides video input.
2. The detection engine processes the frames and identifies people and PPE objects.
3. The violation detection logic evaluates compliance against configured rules.
4. Evidence is stored and linked to the violation record.
5. Relevant users are notified through the alerting system.
6. Supervisors review incidents through the dashboard.

---

## 5. Model Source and Deployment Notes

The PPE detection capability depends on a trained YOLO model stored in the models directory as best.pt. The project is configured to use a model derived from the Construction-PPE-Detection repository, specifically the file Model/ppe.pt, which is downloaded or prepared through the script backend/scripts/download_model.py.

The script first attempts to download the model from the Construction-PPE-Detection repository and then falls back to a Hugging Face repository when needed. The fallback repository is:

- https://huggingface.co/Hansung-Cho/yolov8-ppe-detection

If the model file is missing, the detection engine cannot operate correctly. Therefore, the model must be present at the expected location before running the detection process.

---

## 6. Results and Discussion

The developed system demonstrates that automated PPE monitoring is feasible through a combination of computer vision and structured safety management features. The solution provides a practical prototype for detecting visible PPE violations and supporting immediate response workflows. Its value lies not only in detection accuracy but also in its ability to generate evidence, centralise monitoring information, and support administrative decision-making.

The integration of zone-based configuration and escalation procedures makes the system more suitable for real-world deployment than a simple detection script. By connecting technical detection capabilities with organizational processes, the project advances from a standalone analysis tool to a functional safety management system.

Nevertheless, the system also reveals limitations common to vision-based monitoring, such as dependence on camera angle, lighting conditions, and the quality of the trained model. These challenges suggest that future versions should focus on improved model training, better robustness under varying conditions, and deeper integration with operational safety systems.

---

## 7. Conclusion

This thesis presents a practical and scalable approach to workplace safety monitoring through automated PPE compliance detection. The system combines computer vision, alert management, and web-based administration to offer a meaningful contribution to occupational safety practices. It illustrates how artificial intelligence can be used not merely as a detection tool but as a component of a broader safety assurance framework.

The project contributes to the growing field of intelligent surveillance by showing that real-time PPE monitoring can be implemented in a modular, accessible, and extensible way. Future work may focus on improving detection performance, expanding the range of monitored safety conditions, and integrating the system with larger enterprise safety infrastructures.

---

## 8. Recommended Thesis Title

Intelligent PPE Compliance Monitoring System Using Computer Vision, Rule-Based Safety Logic, and Web-Based Alert Management.

---

## 9. Summary for Academic Submission

This project investigates the application of artificial intelligence for occupational safety management by developing a PPE violation detection and monitoring system. The solution uses a YOLO-based detection model, rule-based confirmation logic, and a dashboard-driven management interface to identify unsafe behaviour and support intervention. The research demonstrates the potential of intelligent systems to reduce reliance on manual inspection while improving compliance monitoring, evidence capture, and response coordination under a system-administrator-led access model.
