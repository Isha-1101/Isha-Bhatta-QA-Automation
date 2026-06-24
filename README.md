# Signup Automation 

## Overview

This project automates the complete signup process for the Authorized Partner platform using Selenium WebDriver with Python.

Website under test:

https://authorized-partner.vercel.app/

The automation covers the full registration workflow across all signup pages and submits the required information without manual intervention.

## Project Structure


signup-automation/
-signup_automation_script.py
-README.md
-test_report.pdf
-demo_video.mp4


## Environment

### Language

-Python 3.9+

### Framework and Libraries

-Selenium 4.x
-WebDriver Manager

### Browser

- Google Chrome

### Driver

- ChromeDriver managed automatically through WebDriver Manager

## Prerequisites

Before running the script, ensure the following are installed:

- Python 3.x
- Google Chrome
- pip

## Installation

Install dependencies:


pip install -r requirements.txt


## Running the Automation

Execute the script using:


python3 signup_automation_script.py


The script will automatically:

1. Open the registration website.
2. Accept the terms and conditions.
3. Complete the agency information form.
4. Create account credentials.
5. Submit all registration forms.
6. Verify successful completion of the signup process.

## Test Data

The automation generates unique test data during execution to prevent conflicts with existing registrations.

Example:

- Agency Name: Test Agency
- Contact Name: Test User
- Email: Generated dynamically for each execution
- Phone Number: Sample test number
- Password: Test password used for automation

## Assumptions

- The application is accessible during execution.
- Form field identifiers and page structure remain unchanged.
- Chrome is installed on the execution machine.
- Any OTP or email verification mechanism is either disabled in the test environment or handled by the application without manual input.


## Expected Result

The script completes the signup workflow successfully and reaches the final registration confirmation page without requiring any manual interaction.
