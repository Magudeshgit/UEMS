let csrfmiddlewaretoken;
let form;
let formsubmit;
let files;
let fileObj = {}
let successArray = [];
const fileDetailsft = document.createElement('input');
fileDetailsft.type = 'hidden';
fileDetailsft.name = 'file_details';

const infodiv = document.createElement('div')

document.addEventListener('DOMContentLoaded', ()=>{
    files = document.querySelectorAll(".file-inp");
    formsubmit = document.querySelector('.form-submit')
    form = document.querySelector(".primary-form")
    form.appendChild(fileDetailsft);

    csrfmiddlewaretoken = document.getElementsByName("csrfmiddlewaretoken")[0].value
  
    form.addEventListener('submit', handleForm)
})

async function handleFile(fileInput) {
    const selectedFiles = Array.from(fileInput.files)
    const fileMetadata = selectedFiles.map(file => ({
        name: file.name,
        size: file.size,
        content_type: file.type || "application/octet-stream"
    }))
    const response = await propogate_to_get_signature(fileMetadata)
    if (!response.ok) return failureHandling()
    const grants = await response.json()
    const pendingFiles = {}

    for (const file of selectedFiles) {
        const grant = grants[file.name]
        if (!grant || !grant.key || !grant.url) return failureHandling()
        pendingFiles[grant.key] = {
            original_name: file.name,
            purl: grant.url,
            filesize: file.size,
            file: file,
            purpose: fileInput.getAttribute("data-purpose")
        }
    }

    const sendingStatus = await sendFiles(pendingFiles)
    if (sendingStatus) {
        Object.assign(fileObj, pendingFiles)
        return true
    }
    return false
}

function failureHandling() {
    infodiv.innerHTML = `<div role="alert" class="alert alert-warning bg-red-300 py-3 mt-4 rounded-md">
                <svg xmlns="http://www.w3.org/2000/svg" class="h-6 w-6 shrink-0 stroke-current" fill="none" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
                </svg>
                <span>An Error occured, while trying to upload your file, please retry</span>
                </div>`

    formsubmit.innerHTML = `Re-Submit`
    formsubmit.removeAttribute('disabled')
    return false
}

async function handleForm(event) {
    event.preventDefault();
    frontEndOps();
    guardPage();


    for (const file of files){
        await handleFile(file)
    }

    window.onbeforeunload = null;

    const filedt = JSON.stringify(Object.fromEntries(
        Object.entries(fileObj).map(([key, details]) => [key, {
            original_name: details.original_name,
            filesize: details.filesize,
            purpose: details.purpose,
            content_type: details.file.type || "application/octet-stream"
        }])
    ));

    fileDetailsft.value = filedt;
    clearFileInputs()        
    // form.submit();
}


function isAllTrue(arr) {
  return arr.every(Boolean);
}

function guardPage() {
    window.onbeforeunload = ()=>{
        return "File Upload on progress, do you want to quit?"
    }   
}

function clearFileInputs(){
    files.forEach(file=>{
        file.value = ''
    })
}

async function sendFiles(fileDetails){
    const successPromises = Object.keys(fileDetails).map(file=>
        fetch(fileDetails[file].purl, {
            method: "PUT",
            headers: {
                "Content-type": fileDetails[file].file.type
            },
            body: fileDetails[file].file,
        })  
    )
    const results = await Promise.all(successPromises)
    const allOk = results.every(resp => resp.ok);

    if (!allOk) {
        failureHandling();
        return false;
    }
    return true;
}

async function frontEndOps(){
    formsubmit.innerHTML = `<span class="loading loading-spinner loading-xs"></span> Please wait while we upload your files`
    formsubmit.setAttribute('disabled', 'disabled')

    infodiv.innerHTML = `<div role="alert" class="alert alert-warning bg-yellow-300 py-3 mt-4 rounded-md">
                <svg xmlns="http://www.w3.org/2000/svg" class="h-6 w-6 shrink-0 stroke-current" fill="none" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
                </svg>
                <span>Please do not close or refresh this screen/window</span>
                </div>`
    form.appendChild(infodiv)
}
async function propogate_to_get_signature(filenameArray) {
    const form = new FormData()
    form.append("filenameArray", JSON.stringify(filenameArray))

    form.append("type", "put_object")
    const resp = await fetch(`${window.location.origin}/api/provision/presigned-url/`, {
        method: "POST",
        headers: {
            "X-CSRFToken": csrfmiddlewaretoken
        },
        body: form,
        credentials: "same-origin"
    })

    return resp;
}

function truth_array(length) {
    const b = new Array();
    for (i = 0; i < length; i++) {
        b.push(false);
    }
    return b;
}

function get_total_filesize(files) {
    let totalsize = 0;
    Array.from(files).forEach((file) => {
        totalsize += file.files[0].size;
    });

    return totalsize;
}
