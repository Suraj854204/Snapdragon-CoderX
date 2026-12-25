function greet(name, callback) {
    console.log("Hello " + name);
    callback();
  }
  greet("User", () => console.log("Greeting done!"));
  