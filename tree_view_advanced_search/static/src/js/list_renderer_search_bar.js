/** @odoo-module */
import { ListRenderer } from "@web/views/list/list_renderer";
import { patch } from "@web/core/utils/patch";
import { DateRange } from "./components/date_range";

patch(ListRenderer.prototype, {
    setup(){
        super.setup();
        this.domain = [],
        this.selectedItem = null,
        this.filtersVisible = false  // Start with filters hidden
    },
    // Function for search while clicking "ENTER BUTTON"
    _onKeyPress(ev, name, obj) {
        if (ev.key === "Enter" && ev.currentTarget.value.trim() !== '') {
            obj.addTag(ev.currentTarget.value.trim(), name);
            ev.currentTarget.value = '';
            const Domain = obj._getInputValueAndDomain(ev, name);
            obj._getResultData(Domain);
        }
    },
    // Function to add search data in a pill structure
    addTag(tagText, name) {
        const tag = document.createElement('span');
        tag.className = 'tag';
        tag.textContent = tagText;
        const removeButton = document.createElement('i');
        removeButton.className = 'fa fa-close';
        removeButton.addEventListener('click', () => this.removeTag(tag, name));
        tag.appendChild(removeButton);
        document.getElementById(name+'Container').appendChild(tag);
    },
    // Search function to filter, based on the input
    _onClick_search: function(ev, name) {
        this.addTag(ev.target.previousElementSibling.value, name);
        ev.target.previousElementSibling.value = '';
        const Domain = this._getInputValueAndDomain(ev, name);
        this._getResultData(Domain);
    },
    // To set the domain for filter based on the user input
    _getInputValueAndDomain(ev, name) {
        const tags = ev.currentTarget.closest('.search-input, .search-input-compact').querySelectorAll('.tag');
        const inputValues = [];
        tags.forEach(tag => {
            inputValues.push(tag.textContent);
        });
        var Domain =[]
        if (inputValues.length>1) {
            for (let input=0; input<inputValues.length; input++) {
                if (input != inputValues.length-1){
                    Domain.splice(input, 0, '|');
                }
                Domain.push([name, 'ilike', inputValues[input]])
            }
        }
        else {
            Domain.push([name, 'ilike', inputValues[0]])
        }
        return Domain;
    },
    //Passing the domain to filter
    _getResultData(Domain) {
        if (((this.domain).length == 0) && (this.__owl__.parent.parent.props.domain[0] != null)) {
            this.domain = this.__owl__.parent.parent.props.domain;
        }
        this.env.searchModel.clearQuery();
        var result_domain = this.updateDomain(this.domain, Domain);
        this.domain = result_domain;
        this.env.searchModel.splitAndAddDomain(result_domain);
    },
    // To set all the Domains with proper balancing
    updateDomain(default_domain, new_domain) {
        // Remove any existing filters for the same field
        var result_domain = [...default_domain];  // Create a copy
        
        for (let new_index = 0; new_index < new_domain.length; new_index++) {
            for(let index = 0; index < result_domain.length; index++) {
                if(Array.isArray(result_domain[index]) && Array.isArray(new_domain[new_index]) && 
                   result_domain[index][0] == new_domain[new_index][0]) {
                    result_domain.splice(index, 1);
                    index--;
                }
            }
        }
        
        // If we have new domain conditions to add
        if (new_domain.length !== 0) {
            if (result_domain.length === 0) {
                // No existing domain, just use new domain
                result_domain = [...new_domain];
            } else {
                // Combine existing domain with new domain using AND
                // Simply append the new condition(s) and add one & operator
                result_domain.push(...new_domain);
                result_domain.unshift('&');
            }
        }
        
        return result_domain;
    },
    // To Remove the added filter
    removeTag(tag, name) {
        let tagValue = tag.childNodes[0].nodeValue.trim();
        const Domain = [name, 'ilike', tagValue]
        let found = false;
        this.domain = this.domain.filter(function(domain) {
            if (JSON.stringify(domain) == JSON.stringify(Domain)) {
                found = true;
                return false;
            }
            return true;
        });
        if (found) {
            const index = this.domain.indexOf("|");
            if (index !== -1) {
                this.domain.splice(index, 1);
            }
        }
        this.env.searchModel.clearQuery();
        this.env.searchModel.splitAndAddDomain(this.domain);
        tag.remove();
    },
    // Function for filter in selection field - SIMPLE clean filtering
    changeStateSelection(name, value) {
        const domain = [name, '=', value]  // Use exact match for selection fields
        const Domain = [domain]
        
        if (value == this.selectedItem) {
            // Remove the filter - toggle off
            this.selectedItem = null
            this.domain = this.domain.filter(item => JSON.stringify(item) !== JSON.stringify(domain));
            this.env.searchModel.clearQuery();
            this.env.searchModel.splitAndAddDomain(this.domain);
        }
        else {
            // Add the new filter
            this.selectedItem = value;
            this._getResultData(Domain);
        }
    },
    // Function to clear all filters (Reset button)
    clearAllFilters() {
        // Clear all tag containers (both compact and legacy)
        const searchInputs = document.querySelectorAll('.search-input, .search-input-compact');
        searchInputs.forEach(container => {
            const tags = container.querySelectorAll('.tag');
            tags.forEach(tag => tag.remove());
        });
        
        // Clear all text input fields (both compact and legacy)
        const textInputs = document.querySelectorAll('.input_data, .input_data_compact');
        textInputs.forEach(input => {
            input.value = '';
        });
        
        // Reset selectedItem for dropdowns
        this.selectedItem = null;
        
        // Clear domain and refresh
        this.domain = [];
        this.env.searchModel.clearQuery();
        
        // Reset any date inputs
        const dateInputs = document.querySelectorAll('input[type="date"], .o_datetime_input input');
        dateInputs.forEach(input => {
            input.value = '';
        });
        
        // Reload the view
        this.env.searchModel.search();
    },
    // Function to toggle filter visibility
    toggleFilters() {
        this.filtersVisible = !this.filtersVisible;
        
        // Find filter input cells and reset icons
        const filterCells = document.querySelectorAll('.filter-input-cell');
        const resetIcons = document.querySelectorAll('.filter-reset-icon');
        const toggleIcons = document.querySelectorAll('.filter-toggle-icon');
        
        // Toggle filter input cells visibility
        filterCells.forEach((cell) => {
            if (this.filtersVisible) {
                // Show filter inputs
                cell.classList.remove('hidden');
                cell.style.display = '';
            } else {
                // Hide filter inputs
                cell.classList.add('hidden');
                cell.style.display = 'none';
            }
        });
        
        // Toggle reset icons visibility (same state as filters)
        resetIcons.forEach((resetIcon) => {
            if (this.filtersVisible) {
                // Show reset icon with filters
                resetIcon.classList.remove('hidden');
            } else {
                // Hide reset icon with filters
                resetIcon.classList.add('hidden');
            }
        });
        
        // Update toggle icon and tooltip
        toggleIcons.forEach((toggleIcon) => {
            if (this.filtersVisible) {
                toggleIcon.className = 'fa fa-eye-slash filter-toggle-icon';
                toggleIcon.title = 'Hide Filters';
            } else {
                toggleIcon.className = 'fa fa-eye filter-toggle-icon';
                toggleIcon.title = 'Show Filters';
            }
        });
    },
    // Function for filter in Date field
    changeDate(name, date){
        if (date.from && date.to) {
            var Domain = ['&', [name, '>=', date.from], [name, '<=', date.to]]
        }
        if (date.from && date.to == false) {
            var Domain = [[name, '>=', date.from]]
        }
        if (date.from == false && date.to) {
            var Domain = [[name, '<=', date.to]]
        }
        this._getResultData(Domain);
    },
})
ListRenderer.components = {...ListRenderer.components, DateRange}
