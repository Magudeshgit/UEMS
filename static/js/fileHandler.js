let csrfmiddlewaretoken;
let form;
let formsubmit;
let files;
let fileObj = {}
let successArray = [];
const infodiv = document.createElement('div')

document.addEventListener('DOMContentLoaded', ()=>{
    files = document.querySelectorAll(".file-inp");
    formsubmit = document.querySelector('.form-submit')
    form = document.querySelector(".primary-form")
    csrfmiddlewaretoken = document.getElementsByName("csrfmiddlewaretoken")[0].value
  
    form.addEventListener('submit', handleForm)
})

async function handleFile(fileInput) {
    let selectedFiles = fileInput.files
    let nameArray = new Array()

    for (let index = 0; index < selectedFiles.length; index++) {
        let generated_name = `${uuidv4(selectedFiles[index].name)}.${selectedFiles[index].name.split('.')[1]}`
        nameArray.push(generated_name)
        fileObj[generated_name] = {
            original_name: selectedFiles[index].name,
            purl: "",
            filesize: selectedFiles[index].size,
            file: selectedFiles[index],
            purpose: fileInput.getAttribute("data-purpose")
        }
    }
    let purls = await (await propogate_to_get_signature(nameArray)).json()
    fileObj = populate_with_urls(fileObj, purls)

    const sendingStatus = await sendFiles(fileObj)
    if (sendingStatus) return true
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

        const filedt = JSON.stringify(fileObj);
        const fileDetailsft = document.createElement('input');
        fileDetailsft.type = 'hidden';
        fileDetailsft.name = 'file_details';
        fileDetailsft.value = filedt;

        form.appendChild(fileDetailsft);
        clearFileInputs()
        
        
        form.submit();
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

function populate_with_urls(fileObj, purls){
    Object.keys(purls).forEach(filename=>{
        console.log(filename, purls[filename])
        fileObj[filename]["purl"] = purls[filename] 
    })
    console.log(fileObj)
    return fileObj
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

function uuidv4() {
    return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(
        /[xy]/g,
        function (c) {
        const r = (Math.random() * 16) | 0,
            v = c == "x" ? r : (r & 0x3) | 0x8;
        return v.toString(16);
        }
    );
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