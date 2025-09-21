import time
import random
from collections import defaultdict
from selenium import webdriver
from selenium.webdriver.edge.options import Options
from selenium.webdriver.support.ui import Select
from selenium.webdriver.common.keys import Keys
from selenium.common.exceptions import NoSuchElementException, ElementClickInterceptedException
import asyncio
from concurrent.futures import ThreadPoolExecutor
import requests
import base64

filipino_names = ['Juan', 'Maria', 'Jose', 'Ana', 'Pedro', 'Rosa', 'Miguel', 'Isabel', 'Antonio', 'Carmen', 'Luis', 'Elena', 'Carlos', 'Sofia', 'Manuel', 'Lucia', 'Francisco', 'Dolores', 'Angel', 'Teresa', 'Javier', 'Pilar', 'Fernando', 'Concepcion', 'Rafael', 'Mercedes', 'Diego', 'Victoria', 'Alberto', 'Esperanza', 'Roberto', 'Celia', 'Enrique', 'Gloria', 'Adrian', 'Beatriz', 'Oscar', 'Alicia', 'Mario', 'Monica', 'Sergio', 'Silvia', 'Ricardo', 'Patricia', 'Eduardo', 'Cristina', 'Hugo', 'Angela', 'Ruben', 'Margarita', 'Felipe', 'Eva']
last_names = ['Santos','Reyes','Dela Cruz','Cruz','Garcia','Mendoza','Bautista','Lopez','Ramos','Navarro','Aquino','Fernandez','Delgado','Morales','Castillo','Gonzales','Domingo','Herrera','Gutierrez','Valdez','Ocampo','Perez','Torres','Villanueva','Flores','Martinez','Silva','Pascual','Pineda','Santos-Reyes','Alcantara','Neri','Cabrera','Angeles','Salazar','Co','Sy','Lim','Chan','Jacinto','Bengzon','Sison','Tan','Dimaculangan','Magbanua','Padilla','Quisumbing']

# Track used names to avoid repeats
used_names = set()

# Define responses to avoid (case-insensitive matching)
AVOID_RESPONSES = [
    'others',
    '65 years old and above',
    '55-64 years old',
    '45-54 years old',
    '35-44 years old',
    'Prefer not to answer',
    '₱50,000 and above',
    '₱40,000 - ₱49,999',
    '₱30,000 - ₱39,999',
    'disagree', 
    'strongly disagree',
    'unlikely',
    'very unlikely',
    'unimportant',
    'Uninterested',
    'Very Uninterested',
    'very unimportant',
    'hindi',  # Filipino for "no"
    'hindi sumasang-ayon',  # Filipino for "disagree"
    'lubos na hindi sumasang-ayon',  # Filipino for "strongly disagree"
    'hindi mahalaga',  # Filipino for "unimportant"
    'hindi gaanong mahalaga'  # Filipino for "very unimportant"
]
    # Enable diagnostic dumps to see detected radio groups and options
DIAGNOSTIC = True

# Phrases that indicate a follow-up text field for an "Other(s)" choice
FOLLOWUP_KEYWORDS = [
    'in the previous question',
    'If you selected'
    'Others'
]

def is_followup_field(label_text, question_text):
    """Return True if the field looks like a follow-up 'Other(s) - please specify' text field"""
    combined = ((label_text or '') + ' ' + (question_text or '')).lower()
    for kw in FOLLOWUP_KEYWORDS:
        if kw in combined:
            return True
    return False

def should_avoid_option(option_text):
    """Check if an option should be avoided based on its text content"""
    if not option_text:
        return False
    
    option_lower = option_text.lower().strip()
    
    # Check against our avoid list
    for avoid_term in AVOID_RESPONSES:
        if avoid_term in option_lower:
            return True
    
    return False

def filter_good_options(options_list):
    """Filter out options that should be avoided, return good options"""
    good_options = []
    
    for option in options_list:
        try:
            # Get option text - try multiple attributes
            option_text = ''
            if hasattr(option, 'text') and option.text:
                option_text = option.text
            elif hasattr(option, 'get_attribute'):
                option_text = option.get_attribute('value') or option.get_attribute('label') or ''
            
            # Skip empty options (often the first "Select an option" choice)
            if not option_text or option_text.strip() == '':
                continue
                
            # Check if this option should be avoided
            if not should_avoid_option(option_text):
                good_options.append(option)
                print(f"✅ Good option: '{option_text}'")
            else:
                print(f"❌ Skipping avoided option: '{option_text}'")
                
        except Exception as e:
            print(f"Error processing option: {e}")
            continue
    
    return good_options

barangays = ['Brgy. Assumption', 'Brgy. Avanceña', 'Brgy. Cacub', 'Brgy. Caloocan', 'Brgy. Carpenter Hill', 'Brgy. Conception', 'Brgy. Esperanza', 'Brgy. General Paulino Santos', 'Brgy. Mabini', 'Brgy. Magsaysay', 'Brgy. Mambucal', 'Brgy. Morales', 'Brgy. Namnama', 'Brgy. New Pangasinan', 'Brgy. Paraiso', 'Brgy. Zone I', 'Brgy. Zone II', 'Brgy. Zone III', 'Brgy. Zone IV', 'Brgy. Rotonda', 'Brgy. San Isidro', 'Brgy. San Roque']

url = "https://docs.google.com/forms/d/e/1FAIpQLSdBzpZ9v0RoKnNBtJcf7LRWGstybOreP5GAI-s8aK1IhcFvxA/viewform"

# Number of browser instances to open (set to 10 by user request)
BROWSER_INSTANCES = 10
# If True: only open the form pages in multiple browsers and do not run automation/fill/submit
OPEN_ONLY = False

# 2Captcha API key - replace with your actual key from https://2captcha.com/
CAPTCHA_API_KEY = "b566ba6e4dff55404cb4f3991661563e"

def process_instance(i):
    options = Options()
    options.add_argument("--incognito")
    driver = webdriver.Edge(options=options)
    print(f"\n--- Starting browser instance {i+1}/{BROWSER_INSTANCES} ---")
    driver.get(url)
    time.sleep(5)  # increase wait
    print("Page loaded")

    # Debug: find all entry inputs
    all_inputs = driver.find_elements("xpath", "//input[starts-with(@name, 'entry.')]")
    print(f"Found {len(all_inputs)} entry inputs")
    for inp in all_inputs:
        print(f"Name: {inp.get_attribute('name')}, Type: {inp.get_attribute('type')}, Label: {inp.get_attribute('aria-label')}")

    # Helper: fill visible text/email inputs and textareas using JS to dispatch input events
    def fill_visible_fields():
        script = r"""
        const selectors = ["input[type='text']","input[type='email']","textarea","div[role='textbox']","[contenteditable='true']","input:not([type])"];
        const els = Array.from(document.querySelectorAll(selectors.join(',')));
        const visible = els.filter(e => {
            const rect = e.getBoundingClientRect();
            return rect.width > 0 && rect.height > 0 && window.getComputedStyle(e).visibility !== 'hidden';
        });
        return visible.map(e => {
            // try to find nearby question text by looking at previous siblings and ancestors
            function findQuestionText(el){
                try{
                    let p = el;
                    while(p){
                        let sib = p.previousElementSibling;
                        while(sib){
                            const t = (sib.innerText||'').trim();
                            if(t && t.length>1 && t.length<200) return t;
                            sib = sib.previousElementSibling;
                        }
                        p = p.parentElement;
                    }
                }catch(e){}
                return '';
            }
            const question = findQuestionText(e) || '';
            return { tag: e.tagName.toLowerCase(), name: e.getAttribute('name') || null, role: e.getAttribute('role') || null, contenteditable: e.getAttribute('contenteditable') || null, label: e.getAttribute('aria-label') || e.getAttribute('placeholder') || '', question };
        });
        """
        return driver.execute_script(script)

    # Call once to inspect visible fields
    visible_before = fill_visible_fields()
    print(f"Visible fields before filler: {len(visible_before)}")
    for v in visible_before:
        print(v)

    # Batch-set visible inputs using JS so we don't rely on name attributes
    def fill_visible_and_set(values):
        # Enhanced setter: set value/textContent, set attribute 'value' when applicable,
        # and dispatch 'input' and 'change' events so handlers pick up the change.
        set_script = r"""
        const selectors = ["input[type='text']","input[type='email']","textarea","div[role='textbox']","[contenteditable='true']","input:not([type])"];
        const els = Array.from(document.querySelectorAll(selectors.join(','))).filter(e => {
            const rect = e.getBoundingClientRect();
            return rect.width > 0 && rect.height > 0 && window.getComputedStyle(e).visibility !== 'hidden';
        });
        for (let i = 0; i < arguments[0].length && i < els.length; i++) {
            const val = arguments[0][i];
            const el = els[i];
            try {
                el.focus && el.focus();
                if (el.tagName.toLowerCase() === 'div' || el.getAttribute('contenteditable') === 'true') {
                    // contenteditable or div role=textbox
                    el.innerText = val;
                    el.textContent = val;
                    // try to set dataset/value for libraries that read attributes
                    try { el.setAttribute('data-value', val); } catch(e){}
                    el.dispatchEvent(new Event('input', { bubbles: true }));
                    el.dispatchEvent(new Event('change', { bubbles: true }));
                    el.blur && el.blur();
                } else {
                    try { el.value = val; } catch(e){}
                    try { el.setAttribute('value', val); } catch(e){}
                    try { el.textContent = val; } catch(e){}
                    el.dispatchEvent(new Event('input', { bubbles: true }));
                    el.dispatchEvent(new Event('change', { bubbles: true }));
                    el.blur && el.blur();
                }
            } catch (e) { /* ignore */ }
        }
        return els.map(e => ({ tag: e.tagName.toLowerCase(), name: e.getAttribute('name') || null, role: e.getAttribute('role') || null, contenteditable: e.getAttribute('contenteditable') || null, label: e.getAttribute('aria-label') || e.getAttribute('placeholder') || '' }));
        """
        return driver.execute_script(set_script, values)

    # Enhanced function to check for required fields and validation errors
    def check_form_validation():
        validation_script = r"""
        // Check for Google Forms validation errors
        const errorMessages = document.querySelectorAll('[role="alert"], .freebirdFormviewerViewItemsErrorText, .freebirdFormviewerViewItemsRequiredText, [data-value="This is a required question"]');
        const hasErrors = errorMessages.length > 0;
        
        // Check for empty required fields
        const requiredFields = document.querySelectorAll('[required], [aria-required="true"], [data-required="true"]');
        let emptyRequired = 0;
        
        for (const field of requiredFields) {
            let isEmpty = false;
            if (field.tagName.toLowerCase() === 'input') {
                isEmpty = !field.value || field.value.trim() === '';
            } else if (field.tagName.toLowerCase() === 'textarea') {
                isEmpty = !field.value || field.value.trim() === '';
            } else if (field.getAttribute('contenteditable') === 'true') {
                isEmpty = !field.innerText || field.innerText.trim() === '';
            }
            if (isEmpty) emptyRequired++;
        }
        
        // Check for visible empty text/email inputs (Google Forms specific)
        const textInputs = Array.from(document.querySelectorAll("input[type='text'], input[type='email'], textarea, div[role='textbox'], [contenteditable='true']"));
        const visibleEmptyInputs = textInputs.filter(e => {
            const rect = e.getBoundingClientRect();
            const isVisible = rect.width > 0 && rect.height > 0 && window.getComputedStyle(e).visibility !== 'hidden';
            if (!isVisible) return false;
            
            let isEmpty = false;
            if (e.tagName.toLowerCase() === 'div' || e.getAttribute('contenteditable') === 'true') {
                isEmpty = !e.innerText || e.innerText.trim() === '';
            } else {
                isEmpty = !e.value || e.value.trim() === '';
            }
            return isEmpty;
        }).length;
        
        // Check for unselected radio button groups
        const radioGroups = {};
        const radios = document.querySelectorAll('input[type="radio"]');
        radios.forEach(radio => {
            const name = radio.name;
            if (name) {
                if (!radioGroups[name]) radioGroups[name] = { total: 0, checked: 0 };
                radioGroups[name].total++;
                if (radio.checked) radioGroups[name].checked++;
            }
        });
        
        let unselectedRadioGroups = 0;
        for (const group in radioGroups) {
            if (radioGroups[group].checked === 0) {
                unselectedRadioGroups++;
            }
        }
        
        return {
            hasValidationErrors: hasErrors,
            emptyRequiredFields: emptyRequired,
            visibleEmptyInputs: visibleEmptyInputs,
            unselectedRadioGroups: unselectedRadioGroups,
            totalIssues: emptyRequired + visibleEmptyInputs + unselectedRadioGroups
        };
        """
        return driver.execute_script(validation_script)

    # Check for visible empty fields (value or innerText empty)
    def get_visible_empty_count():
        check_script = r"""
        const selectors = ["input[type='text']","input[type='email']","textarea","div[role='textbox']","[contenteditable='true']","input:not([type])"];
        const els = Array.from(document.querySelectorAll(selectors.join(','))).filter(e => {
            const rect = e.getBoundingClientRect();
            return rect.width > 0 && rect.height > 0 && window.getComputedStyle(e).visibility !== 'hidden';
        });
        let empty = 0;
        for (const e of els) {
            try {
                let val = '';
                if (e.tagName.toLowerCase() === 'div' || e.getAttribute('contenteditable') === 'true') {
                    val = (e.innerText || '').trim();
                } else {
                    val = (e.value || '').trim();
                }
                if (!val) empty++;
            } catch (err) { }
        }
        return empty;
        """
        return driver.execute_script(check_script)

    # Fallback: focus the first visible input-like element and send keys to active element
    def focus_and_type_first(value):
        focus_script = r"""
        const FOLLOWUP = arguments[0] || [];
        const selectors = ["input[type='text']","input[type='email']","textarea","div[role='textbox']","[contenteditable='true']","input:not([type])"];
        const els = Array.from(document.querySelectorAll(selectors.join(','))).filter(e => {
            const rect = e.getBoundingClientRect();
            return rect.width > 0 && rect.height > 0 && window.getComputedStyle(e).visibility !== 'hidden';
        });
        if (els.length === 0) return null;

        function findQuestionText(el){
            try{
                let p = el;
                while(p){
                    let sib = p.previousElementSibling;
                    while(sib){
                        const t = (sib.innerText||'').trim();
                        if(t && t.length>1 && t.length<200) return t;
                        sib = sib.previousElementSibling;
                    }
                    p = p.parentElement;
                }
            }catch(e){}
            return '';
        }

        for(const el of els){
            try{
                const label = (el.getAttribute('aria-label') || el.getAttribute('placeholder') || '').trim();
                const question = (findQuestionText(el) || '').trim();
                const combined = (label + ' ' + question).toLowerCase();
                let isFollow = false;
                for(const kw of FOLLOWUP){ if(kw && combined.includes(kw)) { isFollow = true; break; } }
                if(isFollow) continue;
                el.focus();
                return { tag: el.tagName.toLowerCase(), label: label || question || '', question };
            }catch(e){}
        }
        return null;
        """
        info = driver.execute_script(focus_script, [k.lower() for k in FOLLOWUP_KEYWORDS])
        if info is None:
            print("No element to focus for typing")
            return False
        try:
            active = driver.switch_to.active_element
            active.send_keys(value)
            print(f"Typed into active element ({info}): {value}")
            return True
        except Exception as e:
            print(f"Failed to type into active element: {e}")
            return False

    # Focus the Nth visible input-like element and type the provided value (safer fallback)
    def focus_and_type_nth(n, value):
        focus_n_script = r"""
        const FOLLOWUP = arguments[1] || [];
        const selectors = ["input[type='text']","input[type='email']","textarea","div[role='textbox']","[contenteditable='true']","input:not([type])"];
        const els = Array.from(document.querySelectorAll(selectors.join(','))).filter(e => {
            const rect = e.getBoundingClientRect();
            return rect.width > 0 && rect.height > 0 && window.getComputedStyle(e).visibility !== 'hidden';
        });
        const idx = arguments[0];
        if (!els || els.length === 0) return null;

        function findQuestionText(el){
            try{
                let p = el;
                while(p){
                    let sib = p.previousElementSibling;
                    while(sib){
                        const t = (sib.innerText||'').trim();
                        if(t && t.length>1 && t.length<200) return t;
                        sib = sib.previousElementSibling;
                    }
                    p = p.parentElement;
                }
            }catch(e){}
            return '';
        }

        // Build list of non-followup visible inputs
        const candidates = [];
        for(const el of els){
            try{
                const label = (el.getAttribute('aria-label') || el.getAttribute('placeholder') || '').trim();
                const question = (findQuestionText(el) || '').trim();
                const combined = (label + ' ' + question).toLowerCase();
                let isFollow = false;
                for(const kw of FOLLOWUP){ if(kw && combined.includes(kw)) { isFollow = true; break; } }
                if(!isFollow) candidates.push({el, label, question});
            }catch(e){}
        }
        if(candidates.length === 0) return null;
        const chosen = candidates[idx] || null;
        if(!chosen) return null;
        try { chosen.el.focus(); } catch(e){}
        return { tag: chosen.el.tagName.toLowerCase(), label: chosen.label || chosen.question || '', index: idx };
        """
        info = driver.execute_script(focus_n_script, n, [k.lower() for k in FOLLOWUP_KEYWORDS])
        if info is None:
            print(f"No element at index {n} to focus for typing")
            return False
        try:
            active = driver.switch_to.active_element
            # clear existing content then type
            active.send_keys(Keys.CONTROL, 'a')
            active.send_keys(Keys.BACKSPACE)
            active.send_keys(value)
            print(f"Typed into focused element ({info}): {value}")
            return True
        except Exception as e:
            print(f"Failed to type into focused element: {e}")
            return False

    # UPDATED: Click visible radio/checkbox choices with filtering
    def click_visible_choices():
        click_script = r"""
        // JavaScript function to check if text should be avoided
        const AVOID_RESPONSES = arguments[0];
        
        function shouldAvoidOption(optionText) {
            if (!optionText) return false;
            const optionLower = optionText.toLowerCase().trim();
            
            for (const avoidTerm of AVOID_RESPONSES) {
                try {
                    // Build a word-boundary regex for single words, fallback to contains
                    const escaped = avoidTerm.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
                    const rx = new RegExp('\\b' + escaped + '\\b', 'i');
                    if (rx.test(optionLower)) return true;
                } catch(e) {
                    if (optionLower.includes(avoidTerm)) return true;
                }
            }
            return false;
        }
        
        function visible(e){ try{ const r=e.getBoundingClientRect(); return r.width>0 && r.height>0 && window.getComputedStyle(e).visibility!=='hidden'; }catch(e){return false;} }
        
        function getOptionText(el) {
            try {
                // Method 1: Direct text content
                let text = (el.innerText || el.textContent || '').trim();
                if (text) return text;
                
                // Method 2: Check for associated label
                if (el.tagName && el.tagName.toLowerCase() === 'input') {
                    const inputId = el.id || el.getAttribute('id');
                    if (inputId) {
                        const label = document.querySelector(`label[for="${inputId}"]`);
                        if (label) {
                            text = (label.innerText || label.textContent || '').trim();
                            if (text) return text;
                        }
                    }
                }
                
                // Method 3: Check parent elements for text
                let parent = el.parentElement;
                let depth = 0;
                while (parent && depth < 3) {
                    text = (parent.innerText || parent.textContent || '').trim();
                    if (text && text.length < 100) return text;
                    parent = parent.parentElement;
                    depth++;
                }
                
                // Method 4: Check for aria-label
                text = el.getAttribute('aria-label') || el.getAttribute('title') || '';
                if (text) return text;
                
                return '';
            } catch(e) {
                return '';
            }
        }

        // collect candidate elements: explicit inputs, elements with aria-checked, and clickable labels
        const inputCandidates = Array.from(document.querySelectorAll("input[type='radio'], input[type='checkbox']"));
        const ariaChecked = Array.from(document.querySelectorAll('[aria-checked]'));
        const labelEls = Array.from(document.querySelectorAll('label'));

        const candidates = [];

        function pushIfVisible(el){ if(el && visible(el)) candidates.push(el); }

        // prefer the visible clickable ancestor for inputs
        for(const inp of inputCandidates){
            if (!inp) continue;
            // skip inputs that are hidden
            if (!visible(inp) && !visible(inp.parentElement)) continue;
            let clickEl = inp.closest('label') || inp.closest('[role="radio"]') || inp.closest('[role="checkbox"]') || inp.parentElement;
            pushIfVisible(clickEl);
        }

        for(const a of ariaChecked){
            if (!a) continue;
            pushIfVisible(a);
        }

        // add visible labels that have non-empty text (likely choices)
        for(const l of labelEls){
            try{
                if(visible(l) && (l.innerText||'').trim().length>0) candidates.push(l);
            }catch(e){}
        }

        // dedupe candidates
        const uniq = [];
        const seen = new Set();
        for(const c of candidates){
            try{
                const key = (c.outerHTML || c.tagName) + '::' + Math.round(c.getBoundingClientRect().top) + '::' + Math.round(c.getBoundingClientRect().left);
                if(!seen.has(key)){ seen.add(key); uniq.push(c); }
            }catch(e){}
        }

        // Group by radio button groups (by name attribute) instead of vertical clustering
        const radioGroups = {};
        const otherElements = [];
        
        for(const el of uniq){
            try{
                // Check if this element is associated with a radio input
                let radioInput = null;
                if (el.tagName && el.tagName.toLowerCase() === 'input' && el.type === 'radio') {
                    radioInput = el;
                } else {
                    // Look for radio input within this element
                    radioInput = el.querySelector('input[type="radio"]');
                }
                
                if (radioInput) {
                    const name = radioInput.name || 'unnamed_group';
                    if (!radioGroups[name]) radioGroups[name] = [];
                    radioGroups[name].push({element: el, radio: radioInput});
                } else {
                    otherElements.push(el);
                }
            }catch(e){
                otherElements.push(el);
            }
        }

    const result = { clicked: 0, groups: Object.keys(radioGroups).length, otherElements: otherElements.length, skipped: 0, avoided: [], radioGroups: {} };
        
        // Handle radio button groups
        for(const groupName in radioGroups){
            const group = radioGroups[groupName];

            // Build array of {input, element, text}
            const choices = group.map(item => {
                return { input: item.radio, el: item.element, text: getOptionText(item.element) };
            });

            // Filter out options that should be avoided
            const goodOptions = choices.filter(ch => {
                try {
                    const isGood = !shouldAvoidOption(ch.text);
                    if (!isGood) {
                        result.avoided.push(ch.text);
                        result.skipped++;
                        console.log('Avoiding radio option:', ch.text);
                    } else {
                        console.log('Good radio option:', ch.text);
                    }
                    return isGood;
                } catch(e) {
                    console.log('Error checking option, assuming good:', e);
                    return true;
                }
            });

            if (goodOptions.length > 0) {
                // Choose a truly random input from the good options
                const idx = Math.floor(Math.random() * goodOptions.length);
                const chosen = goodOptions[idx];
                try {
                    // Prefer clicking the input itself; if not clickable, click the label
                    if (chosen.input && visible(chosen.input)) {
                        chosen.input.click();
                        console.log('Clicked radio input for:', chosen.text);
                    } else {
                        const lbl = chosen.el.querySelector('label') || chosen.el.closest('label');
                        if (lbl && visible(lbl)) {
                            lbl.click();
                            console.log('Clicked label for radio option:', chosen.text);
                        } else {
                            // fallback to element click
                            chosen.el.click();
                            console.log('Clicked element for radio option (fallback):', chosen.text);
                        }
                    }
                    result.clicked++;
                } catch(e) {
                    try {
                        if (chosen.input) chosen.input.dispatchEvent(new MouseEvent('click', { bubbles: true }));
                        else if (chosen.el) chosen.el.dispatchEvent(new MouseEvent('click', { bubbles: true }));
                        result.clicked++;
                        console.log('Dispatched click event for radio option:', chosen.text);
                    } catch(e2) {
                        console.log('Failed to click/dispatch on radio option:', e2);
                    }
                }
            } else {
                console.log('No good radio options available in group', groupName, ', all were avoided');
            }
            // Add group info to result for diagnostics
            try { result.radioGroups[groupName] = choices.map(c => ({ text: c.text, isGood: !shouldAvoidOption(c.text) })); } catch(e){}
        }
        
        // Handle other elements (checkboxes, standalone elements) with improved clustering
        if (otherElements.length > 0) {
            // Group by proximity (smaller clusters)
            const clusters = {};
            for(const el of otherElements){
                try{
                    const t = Math.round(el.getBoundingClientRect().top/20); // Smaller clusters
                    const l = Math.round(el.getBoundingClientRect().left/50);
                    const key = `${t}_${l}`;
                    clusters[key] = clusters[key] || [];
                    clusters[key].push(el);
                }catch(e){}
            }
            
            for(const k in clusters){
                const group = clusters[k];
                
                // Filter out options that should be avoided
                const goodOptions = group.filter(el => {
                    try {
                        const text = getOptionText(el);
                        const isGood = !shouldAvoidOption(text);
                        if (!isGood) {
                            result.avoided.push(text);
                            result.skipped++;
                        }
                        return isGood;
                    } catch(e) {
                        return true; // If we can't get text, assume it's OK
                    }
                });
                
                if (goodOptions.length > 0) {
                    const choice = goodOptions[Math.floor(Math.random() * goodOptions.length)];
                    try { 
                        choice.click(); 
                        result.clicked++; 
                        console.log('Clicked good option:', getOptionText(choice));
                    }
                    catch(e){ 
                        try{ 
                            choice.dispatchEvent(new MouseEvent('click', { bubbles: true })); 
                            result.clicked++; 
                            console.log('Dispatched click to good option:', getOptionText(choice));
                        }catch(e2){
                            console.log('Failed to click option:', e2);
                        } 
                    }
                }
            }
        }
        
        return result;
        """
        try:
            res = driver.execute_script(click_script, AVOID_RESPONSES)
            print(f"Clicked choices: {res}")
            if res.get('avoided'):
                print(f"Avoided negative options: {res['avoided']}")
            return res
        except Exception as e:
            print(f"click_visible_choices failed: {e}")
            return None

    # Build values list for visible fields and set them
    # Generate a unique Filipino full name and matching email for this page
    def generate_unique_name():
        for _ in range(10000):
            first = random.choice(filipino_names)
            last = random.choice(last_names)
            full = f"{first} {last}"
            if full not in used_names:
                used_names.add(full)
                return first, last, full
        # fallback
        num = random.randint(1000,9999)
        full = f"{random.choice(filipino_names)} {random.choice(last_names)} {num}"
        used_names.add(full)
        return full.split()[0], full.split()[-1], full

    first, last, page_full_name = generate_unique_name()
    # email local part: first + last + randomnumber
    email_local = f"{first.lower()}{last.lower().replace(' ','')}{random.randint(10,999)}"
    page_email = f"{email_local}@gmail.com"

    values = []
    name_assigned = False
    email_assigned = False
    for item in visible_before:
        lname = (item.get('label') or '').lower()
        qtext = (item.get('question') or '').lower()
        tag = (item.get('tag') or '').lower()
        # Decide based on label or nearby question text
        # If this looks like a follow-up 'Others' free-text, leave it blank
        if is_followup_field(lname, qtext):
            values.append('')
            continue

        if ('email' in lname) or ('email' in qtext) or ('e-mail' in lname) or ('e-mail' in qtext):
            values.append(page_email)
            email_assigned = True
        elif ('name' in lname) or ('name' in qtext) or ('pangalan' in lname) or ('pangalan' in qtext) or ('iyong' in lname) or ('iyong' in qtext):
            values.append(page_full_name)
            name_assigned = True
        else:
            # if not labeled, prefer to assign the Name to the first unlabeled text-ish field
            if (not name_assigned) and tag in ('input','textarea','div'):
                values.append(page_full_name)
                name_assigned = True
            else:
                # default to page_full_name instead of 'Other' so the Name field is always a real name
                values.append(page_full_name)

    visible_after = fill_visible_and_set(values)
    print(f"Visible fields after filler: {len(visible_after)}")
    for v in visible_after:
        print(v)

    # If Name question was present but still blank visually, attempt to type directly into it
    try:
        name_index = None
        # visible_before contains 'question' so prefer to locate by question text
        for idx, v in enumerate(visible_before):
            lbl = (v.get('label') or '').lower()
            q = (v.get('question') or '').lower()
            if 'name' in lbl or 'name' in q or 'pangalan' in lbl or 'pangalan' in q or 'iyong' in lbl or 'iyong' in q:
                name_index = idx
                break
        # fallback: if no explicit label matched, pick first input-like index
        if name_index is None and len(visible_after) > 0:
            name_index = 0
        if name_index is not None:
            # try typing the full name into the detected index
            typed_ok = focus_and_type_nth(name_index, page_full_name)
            if not typed_ok:
                print("Typing fallback into name field failed")
    except Exception as e:
        print(f"Name typing fallback exception: {e}")

    # Click visible radio/checkbox choices initially (now with filtering)
    click_visible_choices()

    # UPDATED: Fill selects with filtering
    selects = driver.find_elements("xpath", "//select[starts-with(@name, 'entry.')]")
    for sel in selects:
        try:
            select = Select(sel)
            options_list = select.options
            
            # Filter out good options (avoiding negative responses)
            good_options = filter_good_options(options_list)
            
            if good_options:
                chosen = random.choice(good_options)
                select.select_by_value(chosen.get_attribute('value'))
                print(f"Selected good dropdown option: '{chosen.text}'")
            else:
                print("No good options found in dropdown, skipping...")
                
        except Exception as e:
            print(f"Error handling select dropdown: {e}")

    # UPDATED: Fill radios with filtering
    # NOTE: This section is now redundant since click_visible_choices() handles radio buttons
    # Keeping it disabled to avoid conflicts
    """
    radio_groups = defaultdict(list)
    radios = driver.find_elements("xpath", "//input[@type='radio' and starts-with(@name, 'entry.')]")
    for radio in radios:
        name = radio.get_attribute('name')
        radio_groups[name].append(radio)
    
    for name, group in radio_groups.items():
        try:
            # Get labels/text for each radio option and filter
            good_radios = []
            for radio in group:
                # Try to find the label text for this radio - improved method
                label_text = ''
                try:
                    # Method 1: Find associated label by ID
                    radio_id = radio.get_attribute('id')
                    if radio_id:
                        try:
                            label = driver.find_element("xpath", f"//label[@for='{radio_id}']")
                            label_text = label.text.strip()
                        except:
                            pass
                    
                    # Method 2: Check parent elements for text content
                    if not label_text:
                        parent = radio.find_element("xpath", "..")
                        # Get all text content from parent and its children
                        parent_text = parent.get_attribute('textContent') or parent.text or ''
                        # Clean up the text - remove extra whitespace and newlines
                        label_text = ' '.join(parent_text.split()).strip()
                        
                        # If parent text is too long or contains multiple options, try to be more specific
                        if len(label_text) > 100 or label_text.count('\n') > 2:
                            # Try to get text from the specific label element within parent
                            try:
                                label_in_parent = parent.find_element("xpath", ".//label")
                                label_text = label_in_parent.text.strip()
                            except:
                                # Try to get text from span or div elements that might contain the option text
                                try:
                                    text_elements = parent.find_elements("xpath", ".//*[self::span or self::div or self::p]")
                                    for elem in text_elements:
                                        elem_text = elem.text.strip()
                                        if elem_text and len(elem_text) < 50:  # Reasonable length for option text
                                            label_text = elem_text
                                            break
                                except:
                                    pass
                    
                    # Method 3: Check for value attribute as fallback
                    if not label_text:
                        label_text = radio.get_attribute('value') or ''
                        
                    # Method 4: Check aria-label
                    if not label_text:
                        label_text = radio.get_attribute('aria-label') or ''
                        
                except Exception as e:
                    print(f"Error getting label text for radio: {e}")
                    label_text = ''
                
                # Debug output
                print(f"Radio option text: '{label_text}'")
                
                if not should_avoid_option(label_text):
                    good_radios.append((radio, label_text))
                    print(f"✅ Good radio option: '{label_text}'")
                else:
                    print(f"❌ Skipping avoided radio option: '{label_text}'")
            
            # Choose from good options - ensure truly random
            if good_radios:
                # Shuffle the list to ensure randomness
                random.shuffle(good_radios)
                chosen_radio, chosen_text = good_radios[0]  # Take first after shuffle
                chosen_radio.click()
                print(f"🎯 Randomly selected radio option: '{chosen_text}' from group '{name}'")
            else:
                print(f"No good radio options found for group '{name}', skipping...")
                
        except Exception as e:
            print(f"Error handling radio group {name}: {e}")
    """

    # Enhanced form completion function
    def complete_current_page():
        """Fill all visible fields on the current page and return validation status"""
        print("=== Completing current page ===")
        
        # Fill visible text fields
        visible_now = fill_visible_fields()
        if visible_now:
            vals = []
            name_assigned_local = False
            email_assigned_local = False
            
            for item in visible_now:
                lname = (item.get('label') or '').lower()
                qtext = (item.get('question') or '').lower()
                tag = (item.get('tag') or '').lower()
                # If this looks like a follow-up 'Others' free-text, leave it blank
                if is_followup_field(lname, qtext):
                    vals.append('')
                    continue

                if ('email' in lname) or ('email' in qtext) or ('e-mail' in lname) or ('e-mail' in qtext):
                    vals.append(page_email)
                    email_assigned_local = True
                elif ('name' in lname) or ('name' in qtext) or ('pangalan' in lname) or ('pangalan' in qtext) or ('iyong' in lname) or ('iyong' in qtext):
                    vals.append(page_full_name)
                    name_assigned_local = True
                else:
                    if (not name_assigned_local) and tag in ('input','textarea','div'):
                        vals.append(page_full_name)
                        name_assigned_local = True
                    else:
                        vals.append(page_full_name)
            
            filled = fill_visible_and_set(vals)
            print(f"Filled visible fields: {len(filled)}")
        
        # Click radio/checkbox choices (with filtering)
        click_visible_choices()
        
        # Try additional filling attempts for any remaining empty fields
        max_attempts = 5
        for attempt in range(max_attempts):
            validation = check_form_validation()
            print(f"Attempt {attempt + 1}: Validation status = {validation}")
            
            if validation['totalIssues'] == 0:
                print("✅ All fields completed successfully!")
                return True
                
            if validation['visibleEmptyInputs'] > 0:
                success = focus_and_type_first(page_full_name)
                if not success:
                    print("Failed to type into remaining empty fields")
                    
            if validation['unselectedRadioGroups'] > 0:
                click_visible_choices()
                
            time.sleep(0.5)  # Small delay between attempts
        
        # Final validation check
        final_validation = check_form_validation()
        print(f"Final validation: {final_validation}")
        
        if final_validation['totalIssues'] > 0:
            print(f"⚠️  Warning: {final_validation['totalIssues']} issues remain on this page")
            return False
        
        return True

    # Detect common captcha widgets on the page (reCAPTCHA, hCaptcha, generic 'captcha' text)
    def detect_captcha():
        script = r"""
        try {
            // Look for recaptcha/hcaptcha iframes
            const iframes = Array.from(document.querySelectorAll('iframe'));
            for (const f of iframes) {
                const src = (f.getAttribute('src') || '');
                const title = (f.getAttribute('title') || '');
                if (src.toLowerCase().includes('recaptcha') || src.toLowerCase().includes('hcaptcha') || title.toLowerCase().includes('recaptcha') || title.toLowerCase().includes('captcha')) return true;
            }

            // Look for known captcha DOM markers
            if (document.querySelector('.g-recaptcha, .h-captcha, [data-hcaptcha-widget-id], #g-recaptcha, .captcha')) return true;

            // Search visible text for the word 'captcha' or 'I'm not a robot'
            const bodyText = (document.body && document.body.innerText) ? document.body.innerText.toLowerCase() : '';
            if (bodyText.includes('captcha') || bodyText.includes("i'm not a robot") || bodyText.includes('verify that you are human')) return true;

            return false;
        } catch (e) { return false; }
        """
        try:
            return driver.execute_script(script)
        except Exception:
            return False

    # Solve captcha automatically using 2captcha
    def solve_captcha():
        print("Attempting to solve captcha automatically...")
        
        # Get site key for reCAPTCHA
        script = r"""
        try {
            const recaptcha = document.querySelector('.g-recaptcha');
            if (recaptcha) {
                return recaptcha.getAttribute('data-sitekey');
            }
            
            // Look in iframes
            const iframes = document.querySelectorAll('iframe');
            for (const iframe of iframes) {
                const src = iframe.src;
                if (src.includes('recaptcha')) {
                    const url = new URL(src);
                    return url.searchParams.get('k');
                }
            }
            return null;
        } catch (e) {
            return null;
        }
        """
        
        site_key = driver.execute_script(script)
        if not site_key:
            print("Could not find reCAPTCHA site key - falling back to manual")
            return False
        
        current_url = driver.current_url
        
        # Submit to 2captcha
        submit_url = "http://2captcha.com/in.php"
        params = {
            'key': CAPTCHA_API_KEY,
            'method': 'userrecaptcha',
            'googlekey': site_key,
            'pageurl': current_url,
            'json': 1
        }
        
        try:
            response = requests.post(submit_url, data=params)
            result = response.json()
            
            if result.get('status') == 1:
                request_id = result['request']
                print(f"Captcha submitted, request ID: {request_id}")
            else:
                error_msg = result.get('request', 'Unknown error')
                print(f"Failed to submit captcha: {result}")
                if 'ZERO_BALANCE' in str(result):
                    print("No balance in 2Captcha account - switching to manual solving")
                return False
            
            # Wait for solution
            solution_url = "http://2captcha.com/res.php"
            for _ in range(60):  # Wait up to 5 minutes
                time.sleep(5)
                params = {
                    'key': CAPTCHA_API_KEY,
                    'action': 'get',
                    'id': request_id,
                    'json': 1
                }
                response = requests.get(solution_url, params=params)
                result = response.json()
                
                if result.get('status') == 1:
                    token = result['request']
                    print("Captcha solved!")
                    
                    # Inject the token
                    inject_script = f"""
                    try {{
                        const recaptcha = document.querySelector('.g-recaptcha');
                        if (recaptcha) {{
                            const callback = recaptcha.getAttribute('data-callback');
                            if (callback) {{
                                window[callback]('{token}');
                            }} else {{
                                // Try to set the response
                                document.querySelector('textarea[name="g-recaptcha-response"]').value = '{token}';
                            }}
                        }}
                        
                        // Also try to set the global grecaptcha
                        if (window.grecaptcha && window.grecaptcha.getResponse) {{
                            // This might not work, but try
                            const widgets = document.querySelectorAll('.g-recaptcha');
                            for (let i = 0; i < widgets.length; i++) {{
                                try {{
                                    window.grecaptcha.reset(i);
                                    window.grecaptcha.execute(i, {{'response': '{token}'}});
                                }} catch(e) {{}}
                            }}
                        }}
                        
                        return true;
                    }} catch (e) {{
                        return false;
                    }}
                    """
                    
                    success = driver.execute_script(inject_script)
                    if success:
                        print("Captcha token injected successfully")
                        return True
                    else:
                        print("Failed to inject captcha token")
                        return False
                
                elif result.get('request') == 'CAPCHA_NOT_READY':
                    continue
                else:
                    print(f"Captcha solving failed: {result}")
                    return False
            
            print("Captcha solving timed out")
            return False
            
        except Exception as e:
            print(f"Error solving captcha: {e}")
            return False

    # Wait until captcha is no longer detected (manual solve by user)
    def wait_for_captcha_solve(poll_interval=5):
        print(f"Waiting for captcha to be solved manually. Polling every {poll_interval}s. Press Ctrl+C to abort.")
        try:
            elapsed = 0
            while True:
                present = detect_captcha()
                if not present:
                    print(f"Captcha appears cleared after {elapsed}s")
                    return True
                time.sleep(poll_interval)
                elapsed += poll_interval
                if elapsed % 30 == 0:
                    try:
                        fname = f"captcha_wait_{int(time.time())}.png"
                        driver.save_screenshot(fname)
                        print(f"Saved interim screenshot while waiting: {fname}")
                    except Exception:
                        pass
        except KeyboardInterrupt:
            print("Waiting interrupted by user (KeyboardInterrupt)")
            return False

    # Robust Python-side submit helper (tries multiple Selenium strategies)
    def robust_submit(timeout=8):
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.webdriver.support import expected_conditions as EC

        wait = WebDriverWait(driver, timeout)
        candidates = []

        # XPaths to try
        xpaths = [
            "//button[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'submit')]",
            "//span[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'submit')]/ancestor::div[@role='button'][1]",
            "//div[@role='button' and (contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'), 'submit') or contains(., 'Isumite'))]",
            "//div[contains(@aria-label, 'submit') or contains(@aria-label, 'Isumite')]",
            "//div[@role='button' and contains(translate(text(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'), 'isumite')]",
            "//span[contains(translate(text(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'), 'isumite')]/ancestor::div[@role='button']",
            "//button[contains(translate(text(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'), 'isumite')]",
            "//input[@type='submit' and contains(@value, 'Submit')]",
            "//input[@type='submit' and contains(@value, 'Isumite')]",
        ]

        print(f"robust_submit: Looking for submit button with {len(xpaths)} XPaths")
        for xp in xpaths:
            try:
                els = driver.find_elements(By.XPATH, xp)
                print(f"robust_submit: XPath '{xp}' found {len(els)} elements")
                for e in els:
                    if e not in candidates:
                        candidates.append(e)
            except Exception as e:
                print(f"robust_submit: Error with XPath '{xp}': {e}")

        print(f"robust_submit: Total candidates found: {len(candidates)}")
        for i, cand in enumerate(candidates):
            try:
                text = cand.text or cand.get_attribute('innerText') or ''
                print(f"robust_submit: Candidate {i+1}: tag={cand.tag_name}, text='{text[:50]}...'")
            except:
                print(f"robust_submit: Candidate {i+1}: could not get text")

        # Add the earlier found submit_button if present in scope
        try:
            if 'submit_button' in locals() and submit_button:
                candidates.append(submit_button)
        except Exception:
            pass

        # Try clicking candidates
        for el in candidates:
            try:
                driver.execute_script('arguments[0].scrollIntoView({block:"center"});', el)
                driver.execute_script('arguments[0].click();', el)
                time.sleep(1)
                print('robust_submit: JS click attempted successfully')
                return True
            except Exception as e:
                try:
                    el.click()
                    time.sleep(1)
                    print('robust_submit: Selenium click attempted successfully')
                    return True
                except Exception as e2:
                    print(f'robust_submit: failed on candidate: {e2}')
                    continue

        # Last resort: submit ancestor form via JS
        try:
            for el in candidates:
                try:
                    form = driver.execute_script('return arguments[0].closest("form")', el)
                    if form:
                        driver.execute_script('arguments[0].submit()', form)
                        time.sleep(1)
                        print('robust_submit: form.submit() attempted successfully')
                        return True
                except Exception:
                    pass
        except Exception:
            pass

        print("robust_submit: All methods failed")
        return False

    # Complete initial page
    complete_current_page()

    # Click next until submit with enhanced validation
    next_count = 0
    max_next_attempts = 10  # Prevent infinite loops
    
    while next_count < max_next_attempts:
        try:
            # Check if we can find the Next button
            next_button = None
            try:
                next_button = driver.find_element("xpath", "//span[contains(text(),'Susunod') or contains(text(),'Next')]")
            except NoSuchElementException:
                print("No Next button found - checking for Submit button")
                break
            
            # Before clicking Next, ensure current page is properly filled
            print(f"\n=== Before Next click {next_count + 1} ===")
            page_completed = complete_current_page()
            
            if not page_completed:
                print("❌ Current page has unfilled required fields - attempting to continue anyway")
                # You can choose to break here if you want to be strict:
                # break
            
            # Try to click Next
            try:
                next_button.click()
                print(f"✅ Successfully clicked Next button #{next_count + 1}")
                next_count += 1
                time.sleep(2)  # Wait for page transition
                
                # Wait for new page to load and fill it
                time.sleep(1)
                print(f"\n=== After Next click {next_count} - New page loaded ===")
                
            except (ElementClickInterceptedException, Exception) as e:
                print(f"❌ Failed to click Next button: {e}")
                # If clicking Next fails, it might be because of validation errors
                final_validation = check_form_validation()
                if final_validation['totalIssues'] > 0:
                    print(f"Validation issues preventing Next: {final_validation}")
                    # Try one more time to complete the page
                    complete_current_page()
                    try:
                        next_button.click()
                        next_count += 1
                        time.sleep(2)
                    except:
                        print("Still cannot click Next - moving to submit")
                        break
                else:
                    break
                    
        except NoSuchElementException:
            print("No more Next buttons found")
            break
        except Exception as e:
            print(f"Unexpected error during Next navigation: {e}")
            break

    # Click submit with final validation
    try:
        print("\n=== Final submission ===")
        
        # Final page completion
        complete_current_page()
        
        # Look for submit button
        submit_button = driver.find_element("xpath", "//span[contains(text(),'Isumite') or contains(text(),'Submit')]")
        
        # Final validation before submit
        final_validation = check_form_validation()
        if final_validation['totalIssues'] > 0:
            print(f"⚠️ Warning: Submitting with {final_validation['totalIssues']} remaining issues")
        else:
            print("✅ All validations passed - preparing to submit form")

        # Detect captcha BEFORE clicking submit
        try:
            if detect_captcha():
                fname = f"captcha_before_submit_{int(time.time())}.png"
                try:
                    driver.save_screenshot(fname)
                    print(f"⛔ Captcha detected before submit — saved screenshot: {fname}")
                except Exception as se:
                    print(f"⛔ Captcha detected before submit — failed to save screenshot: {se}")
                print("Please solve the captcha manually in the open browser. Waiting for you to solve it.")
                wait_for_captcha_solve()
            # Try robust ways to find a clickable submit element
            clicked_submit = False
            candidates = []
            try:
                # div role=button containing span text
                candidates += driver.find_elements("xpath", "//div[@role='button' and .//span[contains(text(),'Isumite') or contains(text(),'Submit')]]")
            except:
                pass
            try:
                candidates += driver.find_elements("xpath", "//span[contains(text(),'Isumite') or contains(text(),'Submit')]/ancestor::div[@role='button'][1]")
            except:
                pass
            try:
                candidates += driver.find_elements("xpath", "//button[normalize-space(.)='Submit']")
            except:
                pass

            # Remove duplicates
            seen_ids = set()
            uniq_candidates = []
            for c in candidates:
                try:
                    sid = c.id
                except:
                    sid = None
                if sid and sid in seen_ids:
                    continue
                if sid: seen_ids.add(sid)
                uniq_candidates.append(c)

            for cand in uniq_candidates:
                try:
                    driver.execute_script('arguments[0].scrollIntoView({block:"center"});', cand)
                    driver.execute_script('arguments[0].click();', cand)
                    print('Tried JS click on submit candidate')
                    clicked_submit = True
                    break
                except Exception as e:
                    try:
                        cand.click()
                        print('Tried Selenium click on submit candidate')
                        clicked_submit = True
                        break
                    except Exception as e2:
                        print(f'Failed to click this submit candidate: {e2}')

            if not clicked_submit:
                # As a last resort try clicking the original found element
                try:
                    submit_button.click()
                    clicked_submit = True
                    print('Clicked submit_button element directly')
                except Exception as e:
                    print(f'Failed to click submit button with all methods: {e}')

            if clicked_submit:
                print('✅ Submitted (click attempted) — checking for captcha or confirmation')
                time.sleep(3)
                if detect_captcha():
                    fname = f"captcha_after_submit_{int(time.time())}.png"
                    try:
                        driver.save_screenshot(fname)
                        print(f"⛔ Captcha detected after submit — saved screenshot: {fname}")
                    except Exception as se:
                        print(f"⛔ Captcha detected after submit — failed to save screenshot: {se}")
                    print("Please solve the captcha manually in the open browser. Waiting for you to solve it.")
                    wait_for_captcha_solve()
                else:
                    print('✅ No captcha detected after submit — submission likely succeeded')
            else:
                print('❌ Could not find/click a submit element. Check the form and try manually.')
                # Keep browser open for inspection
                # Try robust Python-side submit as a last attempt
                try:
                    ok = robust_submit()
                    if ok:
                        print('robust_submit: succeeded as last-resort')
                    else:
                        print('robust_submit: failed - please inspect manually')
                except Exception as e:
                    print(f'robust_submit attempt exception: {e}')
        except Exception as e:
            print(f"Error during captcha detection/submit flow: {e}")
        
    except NoSuchElementException:
        print("❌ Submit button not found")
    except Exception as e:
        print(f"❌ Error during submission: {e}")

    # Final safety: if captcha still present or submission wasn't clicked, wait for manual inspection
    try:
        still_captcha = detect_captcha()
    except:
        still_captcha = False

    print("Run finished. Browser left open for inspection.")

if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=BROWSER_INSTANCES) as executor:
        futures = [executor.submit(process_instance, i) for i in range(BROWSER_INSTANCES)]
        for future in futures:
            future.result()